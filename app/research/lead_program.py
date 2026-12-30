"""Strictly bounded city grants, independent of the closed five-company continuation."""
from hashlib import sha256
from pathlib import Path
import sys
import time

from ..gpu import lock
from . import lead_account as acct, lead_pilot, store
from .provider import Gap, Tavily
from .pilot import available

CAPS={"A":75,"B":125,"C":180,"D":70,"E":50}
OPS=["search","extract","balance","city-8.2C"]
ROOT=Path(__file__).resolve().parents[2]


def config(phase,run,parent=None):
    from .lead_permit import Config
    target,pool={"A":(20,46),"B":(50,150),"C":(50,70),"D":(10,10),"E":(10,28)}[phase]
    return Config(program=phase,grant_id=str(run),city="Leipzig" if phase=="E" else "Nuremberg",
        persona="Office Manager",commercial=True,provider="tavily",minimum=50,limit=CAPS[phase],
        pool_limit=pool,target=target,priority_ceiling=8,exclude_agencies=True,domain_delay=1,
        plan=dict(mode="enrich" if phase in ("C","D") else "discover",allowance=CAPS[phase],
                  source=str(parent) if phase in ("C","D") else None,depth="selective",
                  buyers=["HR / People and Culture","Workplace Manager","Procurement"]))


def balance(report,held,spent,remaining):
    """Previous 285 + 22 tickets are never released, even after the 18-credit delta settled."""
    if not all(type(v) is int for v in (held,spent,remaining)) or not 0<=spent<=held<=held+remaining<=500:
        raise Gap("Programme allocation is inconsistent.")
    a,k=report["account"],report["key"]
    safe=available(report,307+held,268+spent)
    if ("paygo_limit" not in a or a["paygo_limit"] not in (0,None)
            or any(a.get(f,False) is not False for f in ("auto_topup","auto_recharge","paygo_enabled",
                "pay_as_you_go_enabled","auto_recharge_enabled","auto_topup_enabled"))
            or a["plan_usage"]-k["usage"]!=3 or not 269<=a["plan_usage"]<=269+spent):
        raise Gap("Stop and reconcile account, key and billing controls.")
    if k["limit"] is not None:
        safe=min(safe,k["limit"]-266-held)
    if safe<acct.FLOOR+remaining:
        raise Gap("Insufficient protected headroom.")
    return dict(account=a["plan_usage"],key=k["usage"],provider=1000-a["plan_usage"],paid=0,safe=safe,
                reserved=held,spent=spent,settled=a["plan_usage"]-269,available=min(500-held,safe-acct.FLOOR))


def source_matches(source):
    raw=(acct.archive()/"S82-Live-Discovery"/"Evidence"/"Formal-source.sha256").read_bytes()
    if sha256(raw).hexdigest()!=source:
        raise Gap("Review the sealed implementation.")
    for line in raw.decode().splitlines():
        p=(ROOT/line[66:]).resolve()
        if not p.is_relative_to(ROOT) or sha256(p.read_bytes()).hexdigest()!=line[:64]:
            raise Gap("Implementation changed. Live order stopped.")


def binding(db,run):
    if not lead_pilot.selected() or lead_pilot.selected()!=run or not db.execute(
            "select to_regclass('research.city_orders') t").fetchone()["t"]:
        return None
    return db.execute("""select o.*,engine_identity() cluster, current_database() dbname,
           seen>clock_timestamp()-interval '65 seconds' fresh,deadline>clock_timestamp() valid,
           (select info from city_balances where run=o.id order by at desc limit 1) reading
           from city_orders o where id=%s""",(run,)).fetchone()


def accepts(g,cfg,ready=True):
    p=g.get("controlled")
    return bool(p and cfg.program and p.get("phase")==cfg.program and store.DB==p["dbname"]=="bb_s82_stage"
        and store.PORT==54329 and g["workspace"]==p["workspace"]==lead_pilot.workspace()
        and g["id"]==p["id"]==lead_pilot.selected() and str(p["id"])==cfg.grant_id
        and g["operations"]==OPS and g["provider"]==cfg.provider=="tavily" and g["active"] and not g["closed"]
        and p["config"]==cfg.model_dump() and p["valid"] and p["deadline"]==g["expires"]
        and p["identity"]==p["cluster"] and g["ceiling"]==cfg.limit==CAPS[cfg.program]
        and g["reserve_floor"]>=acct.FLOOR and g["max_target"]==cfg.target
        and (not ready or p["fresh"] and p["state"]=="ready" and p["reading"]))


def status(db,g,campaign):
    from .lead_permit import Config
    p=g["controlled"]
    cfg=Config.model_validate(p["config"])
    ok=(campaign.city,campaign.persona)==(cfg.city,cfg.persona)
    usage=db.execute("""select count(*) filter(where j.unit<>'discover' and j.state not in ('running','queued')) n
                       from jobs j where run=%s""",(g["id"],)).fetchone()
    info=p["reading"] or {}
    return dict(id=str(g["id"]),ready=bool(ok and accepts(g,cfg)),provider=p["state"],phase=cfg.program,
        preset=cfg.model_dump() if ok else None,expires=p["deadline"],reserved=g["reserved"],ceiling=cfg.limit,
        available=0 if g["closed"] else min(info.get("available",0),cfg.limit-g["reserved"]),
        spent=info.get("stage_spent",0),done=usage["n"],pool=cfg.pool_limit,employers=[],
        blocker=p["blocker"] if ok else f"Select {cfg.city} and {cfg.persona} to review stage {cfg.program}.")


def totals(db,hold=None):
    legacy=db.execute("""select count(*) n,sum(measured) spent,count(*) filter(where status<>'ok') bad
        from usage where run in (select id from engine_pilot where state='closed')""").fetchone()
    if (legacy["n"],legacy["spent"],legacy["bad"])!=(22,18,0):
        raise Gap("Previous pilot integrity check failed.")
    rows=db.execute("""select o.phase,g.id,g.reserved,g.ceiling,g.closed,coalesce(sum(c.units),0) held,
        coalesce(sum(u.measured),0) spent,count(u.id) n,
        count(*) filter(where u.id is not null and (c.ticket is null or c.run<>u.run or
         (u.id is distinct from %s and (c.dispatched is null or u.status<>'ok' or
          u.measured is null or u.measured not between 0 and c.units)))) bad
        from city_orders o join engine_grants g on o.id=g.id left join usage u on u.run=o.id
        left join city_requests c on c.ticket=u.id group by o.phase,g.id""",(hold,)).fetchall()
    if (any(r["bad"] or r["ceiling"]!=CAPS[r["phase"]] or r["held"]!=r["reserved"] for r in rows)
            or sum(r["ceiling"] for r in rows)>500 or sum(not r["closed"] for r in rows)>1
            or db.execute("select count(*) n from usage").fetchone()["n"]!=22+sum(r["n"] for r in rows)
            or db.execute("select count(*) n from engine_grants where provider='tavily'").fetchone()["n"]!=1+len(rows)):
        raise Gap("Prior reservation or order is unresolved. No further dispatch.")
    return {r["id"]:r for r in rows}


def mark(ws,run,state,note="",close=False):
    with store.tx(ws,worker=True) as db:
        db.execute("update city_orders set seen=clock_timestamp(),state=%s,blocker=%s where id=%s",(state,note,run))
        if close:
            db.execute("update engine_grants set closed=true where id=%s",(run,))


def probe(provider,ws,run,hold=None):
    with store.tx(ws,worker=True) as db:
        rows=totals(db,hold)
        if db.execute("""select count(*) n from city_balances where at>now()-interval '10 minutes'""").fetchone()["n"]>=9:
            raise Gap("Account reading cooldown. Stop before another request.")
    r=rows[run]
    held=sum(x["held"] for x in rows.values())
    spent=sum(x["spent"] for x in rows.values())
    raw=provider.client.get("/usage",headers={"Cache-Control":"no-cache"}).raise_for_status().json()
    info=balance(raw,held,spent,r["ceiling"]-r["reserved"])
    info.update(stage_spent=r["spent"],stage_held=r["held"])
    with store.tx(ws,worker=True) as db:
        prev=db.execute("select info from city_balances order by at desc limit 1").fetchone()
        if prev and prev["info"]["account"]>info["account"]:
            raise Gap("Billing period or counter changed.")
        db.execute("insert into city_balances(workspace,run,info) values(%s,%s,%s)",(ws,run,store.Jsonb(info)))
    provider.reading=info
    provider.last_probe=time.monotonic()
    return info


def constrain(provider,job,g,endpoint,body):
    from .lead_city import city_queries
    from .lead_worker import targeted
    from .lead_permit import Config
    from .provider import destination
    from .lead_facts import related
    cfg=Config.model_validate(job["config"])
    if not accepts(g,cfg) or getattr(provider,"phase",None)!=cfg.program:
        raise Gap("No active city authorization.")
    if not body:
        return
    if job["unit"]=="discover":
        if endpoint!="search" or cfg.program not in ("A","B","E") or body["query"] not in {q for _,q in city_queries(cfg)}:
            raise Gap("Outside city research scope.")
        return
    with store.tx(job["workspace"],worker=True) as db:
        profile=db.execute("select profile from companies where run=%s and identity=%s and workspace=%s",
                    (job["run"],job["unit"],job["workspace"])).fetchone()["profile"]
    domain=profile["domain"]
    if destination("https://"+domain+"/")!=domain:
        raise Gap("Invalid employer domain.")
    if endpoint=="search":
        if body["query"] not in {targeted(cfg,profile,k,i) for i in (0,1)
                for k in ("website","address","workforce","industry","buyer","canteen","timing","attendance")}:
            raise Gap("Outside targeted scope.")
        body["include_domains"]=[domain]
    elif not all(related(destination(u),domain) for u in body["urls"]):
        raise Gap("Wrong extraction domain.")
    return domain


def dispatch(provider,job,ticket,body):
    from .lead_permit import check
    ws,run=job["workspace"],job["run"]
    with store.tx(ws,worker=True) as db:
        row=totals(db,ticket)[run]
    delta=row["held"]-provider.reading["stage_held"]
    # The entire remaining order was covered at activation. Also reject unexpected drift.
    if delta<0 or provider.reading["safe"]-delta<acct.FLOOR:
        raise Gap("Protected free balance reached.")
    time.sleep(max(0,0.8-(time.monotonic()-getattr(provider,"last_send",0))))
    mark(ws,run,"ready")
    with store.tx(ws,worker=True) as db:
        store.guard(db,job,True)
        g=check(db,job,"search" if "query" in body else "extract")
        if not db.execute("""update city_requests set dispatched=clock_timestamp()
               where workspace=%s and run=%s and ticket=%s and body=%s and dispatched is null
               and exists(select from usage where id=%s and run=%s and status='uncertain')""",
               (ws,run,ticket,store.Jsonb(body),ticket,run)).rowcount:
            raise Gap("Duplicate or mismatched dispatch.")
    provider.last_send=time.monotonic()


def serve(provider,ws,run):
    from . import lead_permit, lead_worker
    with store.tx(ws,worker=True) as db:
        g=lead_permit.get(db,run)
        cfg=lead_permit.Config.model_validate(g["controlled"]["config"])
        if not accepts(g,cfg,False) or db.execute("""select from jobs where run<>%s and state in ('queued','running','paused')""",(run,)).fetchone():
            raise Gap("Invalid or busy city order.")
        source_matches(g["controlled"]["source"])
    acct.history()
    provider.pilot_run=provider.controlled=run
    provider.phase=cfg.program
    wait_for_reading(ws,run)
    info=probe(provider,ws,run)
    print("Preflight",cfg.program,info,flush=True)
    mark(ws,run,"ready")
    last=0
    while True:
        with store.tx(ws,worker=True) as db:
            order=lead_permit.get(db,run)
            if not accepts(order,cfg,False):
                raise Gap("Order changed or expired.")
            totals(db)
            row=db.execute("select state from runs where id=%s",(run,)).fetchone()
        if row and row["state"] not in ("queued","running","paused"):
            wait_for_reading(ws,run)
            info=probe(provider,ws,run)
            mark(ws,run,"closed","Stage finished. Dispatch closed.",True)
            print("Closed",cfg.program,info,flush=True)
            return
        if row and row["state"]!="paused":
            if not lead_worker.step(run,provider):
                time.sleep(1)
            with store.tx(ws,worker=True) as db:
                if db.execute("select 1 from jobs where run=%s and state='failed'",(run,)).fetchone():
                    raise Gap("A worker job failed. Preserve the evidence and stop.")
            mark(ws,run,"ready")
            continue
        if time.monotonic()-last>8:
            mark(ws,run,"ready")
            last=time.monotonic()
        time.sleep(1)


def run(order):
    if order!=lead_pilot.selected():
        raise SystemExit("Select the approved city order.")
    ws=lead_pilot.workspace()
    with lock("research-worker") as held,acct.exclusive():
        if not held:
            raise SystemExit("Worker busy.")
        client=None
        try:
            secret=sys.stdin.buffer.read(513).decode("ascii").strip()
            if not secret.startswith("tvly-") or len(secret)>512:
                raise Gap("Missing protected credential.")
            client=Tavily(secret,metered=True)
            del secret
            serve(client,ws,order)
            return
        except Gap as exc:
            note=str(exc)
        except Exception as exc:
            note="Protected worker stopped. Check local records. "+type(exc).__name__
        finally:
            if client:
                client.client.close()
        mark(ws,order,"blocked",note)
        raise SystemExit(note)


def refresh(provider,job):
    """The stage has an up-front worst-case hold. Keep verifying usage throughout dispatch."""
    ws,run=job["workspace"],job["run"]
    with store.tx(ws,worker=True) as db:
        row=totals(db)[run]
    delta=row["held"]-provider.reading["stage_held"]
    if delta<0 or row["held"]+job["charge"]>row["ceiling"]:
        raise Gap("Stop at the authorized stage limit.")
    if delta+job["charge"]>5 or time.monotonic()-provider.last_probe>120:
        wait_for_reading(ws,run)
        probe(provider,ws,run)
        mark(ws,run,"ready")
    if provider.phase=="C" and row["spent"]>=25:
        from .lead_city import yield_check
        if not yield_check(ws,run,row["spent"]):
            raise Gap("Enrichment stopped after two unproductive 25-credit increments.")


def wait_for_reading(ws,run):
    while True:
        with store.tx(ws,worker=True) as db:
            total=db.execute("""select count(*) n,extract(epoch from min(at)+interval '10 minutes'-now()) wait
                 from city_balances where at>now()-interval '10 minutes'""").fetchone()
        if total["n"]<9:
            return
        mark(ws,run,"ready","Account check cooldown. Dispatch paused.")
        time.sleep(min(20,max(1,float(total["wait"])+0.4)))
