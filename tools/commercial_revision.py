"""Create an append-only version from local dispositions, gated by the reviewed digest."""
import argparse
from datetime import date
import json
from uuid import UUID

from app.research import commercial, founder, lead_rank, lead_permit, store
from tools import lead_demo, recovery_stage
from tools.workplace_sources import baseline,archive,load,records
from tools.commercial_review import scan

DDL="""
create table if not exists research.commercial_versions(
 edition bigint generated always as identity primary key,
 workspace uuid not null, run uuid not null references research.runs(id),
 digest text not null check(length(digest)=64), records jsonb not null check(jsonb_typeof(records)='array'),
 created timestamptz not null default now(), unique(workspace,run,digest)
);
alter table research.commercial_versions enable row level security;
create policy owned on research.commercial_versions for select
 using(workspace=nullif(current_setting('app.workspace',true),'')::uuid);
revoke all on research.commercial_versions from public;
grant select on research.commercial_versions to bb_s82_stage_reader,bb_s82_stage_worker;
"""

def project():
    batch,scope=baseline()
    old,folder=archive()
    cfg=lead_permit.Config.model_validate(batch["run"]["config"])
    review=load(folder/"Decisions.json")
    claims=scan(batch,scope,folder,date.fromisoformat(review["observed"]))
    rows=commercial.build(batch,records("Reviewed-Workplaces"),records("Review-Decisions"),claims,review,cfg,
                          load(old/"Evidence"/"Review.json")["at"][:10])
    founder.validate(lead_rank.handoff(rows,cfg))
    digest=founder.row_digest([commercial.VERSION,scope["run"],batch["run"]["config"],rows])
    return rows,digest,scope,batch

def persist(rows,digest,scope,batch):
    lead_demo.require_stage()
    stage=recovery_stage
    if (store.DB!="bb_s82_stage" or store.PORT!=54329 or stage.docker("inspect","--format",
        '{{index .Config.Labels "s82"}}',stage.CONTAINER).stdout.strip()!=scope["owner"]):
        raise ValueError("Unexpected lab identity")
    run=UUID(scope["run"])
    ws=UUID(scope["owner"])
    with lead_demo.admin() as db:
        db.execute("select pg_advisory_xact_lock(hashtext(%s))",(str(ws),))
        current=db.execute("""select r.config,g.closed,o.state from research.runs r
             join research.engine_grants g on g.id=r.id and g.workspace=r.workspace
             join research.regional_orders o on o.id=r.id and o.workspace=r.workspace
             where r.id=%s and r.workspace=%s""",(run,ws)).fetchone()
        if (not current or current!=(batch["run"]["config"],True,"closed") or
            db.execute("select 1 from research.jobs where state in ('queued','running','paused')").fetchone()):
            raise ValueError("Inactive matching lab run required")
        found={e[0] for e in db.execute("select identity from research.companies where run=%s and workspace=%s",(run,ws))}
        if found!={r["id"] for r in rows}:raise ValueError("Stale identities")
        if not db.execute("select to_regclass('research.commercial_versions')").fetchone()[0]:
            db.execute(DDL)
        db.execute("""insert into research.commercial_versions(workspace,run,digest,records)
                       values(%s,%s,%s,%s::jsonb) on conflict do nothing""",
                   (ws,run,digest,json.dumps(rows,ensure_ascii=False)))
        if db.execute("""select digest from research.commercial_versions where workspace=%s and run=%s
                        order by edition desc limit 1""",(ws,run)).fetchone()[0]!=digest:
            raise ValueError("Cannot replay an obsolete edition")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--record-digest")
    args=parser.parse_args()
    rows,digest,scope,batch=project()
    print(digest,commercial.metrics(rows))
    if args.record_digest:
        if args.record_digest!=digest:raise ValueError("Changed evidence")
        persist(rows,digest,scope,batch)

if __name__=="__main__":main()
