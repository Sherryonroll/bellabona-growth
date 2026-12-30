"""Install one approved, time-limited continuation. No research or result writes."""
import hashlib
import json
from datetime import datetime, timedelta, timezone

from app.research import lead_account as acct, lead_permit, lead_pilot, lead_worker, store
from app.research.provider import Gap
from .lead_demo import admin, require_stage
from .recovery_stage import BASE, CONTAINER, ROOT, docker, sql

FROZEN="6825b7cc71da1a0292328a6a96244597c969be88b92747b746aa87ce97157915"


def schema():
    require_stage()
    if docker("inspect","--format",'{{index .Config.Labels "s82"}}',CONTAINER).stdout.strip()!=(BASE/"operator").read_text().strip():
        raise Gap("Wrong database container.")
    if not sql("select to_regclass('research.engine_pilot')"):
        sql("\\set reader bb_s82_stage_reader\n\\set worker bb_s82_stage_worker\n"+
            (ROOT/"tools/lead_retry.sql").read_text(encoding="utf-8"))
    return sql("select system_identifier from pg_control_system()")


def activate(db,identity,ws,cfg,packet,source,confirmation,until):
    if identity!=db.execute("select engine_identity()").fetchone()[0]:
        raise Gap("Recovery identity mismatch.")
    db.execute("lock table engine_grants in exclusive mode")
    if db.execute("""select 1 where exists(select from engine_grants where provider='tavily')
            or exists(select from usage) or exists(select from runs where id=%s)
            or exists(select from jobs where state in ('queued','running'))""",(cfg.grant_id,)).fetchone():
        raise Gap("Existing pilot, usage or active research requires reconciliation.")
    db.execute("""insert into engine_grants(id,workspace,city,persona,provider,operations,ceiling,
            reserve_floor,max_target,expires) values(%s,%s,%s,%s,'tavily',%s,%s,%s,5,%s)""",
            (cfg.grant_id,ws,cfg.city,cfg.persona,["search","extract","balance","focus="+packet],
             acct.CAP,acct.FLOOR,until))
    db.execute("""insert into engine_pilot(workspace,id,policy,identity,config,packet,source,billing_confirmed,deadline)
            values(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (ws,cfg.grant_id,acct.POLICY,identity,store.Jsonb(cfg.model_dump()),packet,source,confirmation,until))


def main():
    require_stage()
    auth=json.loads((BASE/"authorization.json").read_bytes())
    original=(acct.archive()/"S82-Live-Pilot/Evidence/Frozen-scope.json").read_bytes()
    if hashlib.sha256(original).hexdigest()!=FROZEN:
        raise Gap("Frozen authorization changed.")
    doc=json.loads(original)
    cfg=lead_permit.Config.model_validate(doc["cfg"])
    ws=lead_pilot.workspace()
    pool=lead_worker.focus_pool(cfg,ws,lead_worker.bundle(cfg,ws).read_bytes(),doc["scope_sha256"])
    source=(acct.archive()/"S82-Live-Pilot-Retry/Source-files.sha256").read_bytes()
    for line in source.decode().splitlines():
        sha,name=line.split("  ",1)
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=sha:
            raise Gap("Recheck source fingerprint.")
    now=datetime.now(timezone.utc)
    confirm=datetime.fromisoformat(auth["confirmed"])
    end=datetime.fromisoformat(auth["expires"])
    if not (auth["order"]==cfg.grant_id==str(lead_pilot.selected()) and auth["scope"]==doc["scope_sha256"]
            and auth["policy"]==acct.POLICY and auth["workspace"]==str(ws) and auth["live"] is True
            and auth["paid_off"] is True and auth["recharge_off"] is True and auth["reserve"]==acct.FLOOR
            and auth["cap"]==acct.CAP and auth["source"]==hashlib.sha256(source).hexdigest()
            and auth["operations"]==["search","extract","balance"] and auth["provider"]==cfg.provider=="tavily"
            and now-timedelta(hours=6)<confirm<=now<end<=now+timedelta(hours=2)
            and [r["id"] for r in pool]==doc["ids"] and len(pool)==5):
        raise Gap("Approval or billing confirmation incomplete.")
    with acct.exclusive():
        acct.history()
        identity=schema()
        with admin() as db:
            activate(db,identity,ws,cfg,doc["scope_sha256"],auth["source"],confirm,end)
    print("One sealed allocation. Start the protected preflight.")


if __name__=="__main__":
    main()
