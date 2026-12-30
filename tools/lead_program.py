"""Issue a single nonrenewable city grant. This command never dispatches research."""
import argparse
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
from uuid import uuid4

from app.research import lead_program as prog, lead_account as acct, lead_pilot, store
from app.research.provider import Gap
from . import recovery_stage as stage, lead_demo as demo


def schema():
    demo.require_stage()
    if stage.docker("inspect","--format",'{{index .Config.Labels "s82"}}',stage.CONTAINER).stdout.strip()!=(stage.BASE/"operator").read_text().strip():
        raise Gap("Unexpected lab identity.")
    if not stage.sql("select to_regclass('research.city_orders')"):
        stage.sql("\\set reader bb_s82_stage_reader\n\\set worker bb_s82_stage_worker\n"+
                  (stage.ROOT/"tools/lead_program.sql").read_text(encoding="utf-8"))


def install(db,phase,ws,source,deadline,gate):
    db.execute("lock table engine_grants in exclusive mode")
    completed=db.execute("""select phase,o.id,g.closed,o.state from city_orders o join engine_grants g on o.id=g.id
                 where o.workspace=%s order by phase""",(ws,)).fetchall()
    if ("".join(p[0] for p in completed)!="ABCDE".split(phase)[0]
            or any(not p[2] or p[3]!="closed" for p in completed)
            or db.execute("select 1 from engine_grants where provider='tavily' and not closed").fetchone()
            or db.execute("select 1 from jobs where state in ('queued','running','paused')").fetchone()
            or not db.execute("""select 1 from engine_pilot p join engine_grants g on p.id=g.id where
              p.workspace=%s and p.state='closed' and g.closed and g.ceiling=25 and g.reserved=22""",(ws,)).fetchone()):
        raise Gap("Earlier orders must be closed in sequence.")
    if completed and (not gate or gate.get("prior")!=str(completed[-1][1]) or gate.get("next")!=phase
            or gate.get("approved") is not True or gate.get("source")!=source):
        raise Gap("Previous quality review missing.")
    if phase=="B" and not (gate.get("new_supported",0)>=5 and gate.get("attribution_passed") is True
                            and gate.get("provenance") is True and gate.get("automatic") is True):
        raise Gap("Discovery threshold not reached.")
    run=uuid4()
    cfg=prog.config(phase,run,completed[-1][1] if completed else None)
    if db.execute("select count(*) from engine_grants where provider='tavily'").fetchone()[0]!=1+len(completed):
        raise Gap("Unknown prior grant.")
    db.execute("""insert into engine_grants(id,workspace,city,persona,provider,operations,ceiling,
        reserve_floor,max_target,expires) values(%s,%s,%s,%s,'tavily',%s,%s,100,%s,%s)""",
        (run,ws,cfg.city,cfg.persona,prog.OPS,cfg.limit,cfg.target,deadline))
    db.execute("""insert into city_orders(phase,id,workspace,identity,config,source,deadline)
        values(%s,%s,%s,engine_identity(),%s,%s,%s)""",
        (phase,run,ws,store.Jsonb(cfg.model_dump()),source,deadline))
    return run


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("phase",choices=list(prog.CAPS))
    phase=parser.parse_args().phase
    demo.require_stage()
    target=acct.archive()/"S82-Live-Discovery"/"Evidence"
    meta=json.loads((target/"Programme.json").read_bytes())
    original=json.loads((stage.BASE/"authorization.json").read_bytes())
    now=datetime.now(timezone.utc)
    if not (meta["caps"]==prog.CAPS and meta["reserve"]==100 and meta["max"]==500 and meta["paid"]==0
            and original["paid_off"] is True and original["recharge_off"] is True
            and now-timedelta(hours=6)<datetime.fromisoformat(original["confirmed"])<=now
            and meta["operator"]==original["workspace"]==str(lead_pilot.workspace())
            and meta["authorized"] is True and meta["usage"]==sha256((target/"Usage.json").read_bytes()).hexdigest()):
        raise Gap("Validate programme limits, billing confirmation and authorized workspace.")
    source=meta["source"]
    prog.source_matches(source)
    gate=json.loads((target/("Gate-"+phase+".json")).read_bytes()) if phase!="A" else None
    with acct.exclusive():
        acct.history()
        schema()
        with demo.admin() as db:
            run=install(db,phase,lead_pilot.workspace(),source,now+timedelta(minutes=115),gate)
        with (target/("Order-"+phase+".json")).open("x",encoding="utf-8") as f:
            json.dump(dict(order=str(run),phase=phase,at=now.isoformat(),source=source),f)
    print("New protected allocation ready for stage",phase,"with ceiling",prog.CAPS[phase])


if __name__=="__main__":
    main()
