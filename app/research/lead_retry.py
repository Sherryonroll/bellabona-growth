"""Controlled lane of lead_worker. All provider POSTs still go through provider.reserve."""
import sys
import time

from ..gpu import lock
from . import lead_account as account, lead_permit, lead_pilot, store
from .provider import Gap, Tavily


def totals(db,g,hold=None):
    row=db.execute("""select count(*) n,coalesce(sum(measured),0) spent,
        count(*) filter(where run<>%s or (id is distinct from %s and
            (status<>'ok' or measured is null or measured not in (0,1)))) problems from usage""",
        (g["id"],hold)).fetchone()
    if row["n"]!=g["reserved"] or row["problems"]:
        raise Gap("Unsettled or conflicting reservations. Keep the holds and reconcile.")
    return row["n"],row["spent"]


def mark(ws,run,state,blocker="",close=False):
    with store.tx(ws,worker=True) as db:
        db.execute("""update engine_pilot set seen=clock_timestamp(),state=%s,blocker=%s where id=%s""",
                   (state,blocker,run))
        if close:
            db.execute("update engine_grants set closed=true where id=%s",(run,))


def read_balance(provider,ws,run,hold=None):
    with store.tx(ws,worker=True) as db:
        g=lead_permit.get(db,run)
        if not g or not g.get("controlled"):
            raise Gap("Pilot is not activated for this workspace.")
        lead_pilot.verify(g,lead_permit.Config.model_validate(g["controlled"]["config"]),False)
        reserved,spent=totals(db,g,hold)
        if db.execute("""select count(*) n from engine_readings where at>now()-interval '10 minutes'"""
                      ).fetchone()["n"]>=9:
            raise Gap("Usage check cooldown. Wait ten minutes and verify the allocation.")
    try:
        report=provider.client.get("/usage",headers={"Cache-Control":"no-cache"}).raise_for_status().json()
        info=account.reconcile(report,reserved,spent)
    except Gap:
        raise
    except Exception:
        raise Gap("Usage unavailable. Check the protected credential, network and free plan.") from None
    with store.tx(ws,worker=True) as db:
        db.execute("insert into engine_readings(workspace,run,info) values(%s,%s,%s)",(ws,run,store.Jsonb(info)))
    provider.last_probe=time.monotonic()
    provider.reading=info
    return info


def authorize_ticket(provider,job,endpoint,ticket,body):
    ws,run=job["workspace"],job["run"]
    with store.tx(ws,worker=True) as db:
        reserved,_=totals(db,lead_permit.get(db,run),ticket)
    info=provider.reading
    delta=reserved-info["reserved"]
    if delta>=5 or time.monotonic()-provider.last_probe>120:
        info=read_balance(provider,ws,run,ticket)
        delta=0
    if delta<0 or info["safe"]-delta<account.FLOOR:
        raise Gap("Protected free balance reached.")
    mark(ws,run,"ready")
    with store.tx(ws,worker=True) as db:
        store.guard(db,job,True)
        g=lead_permit.check(db,job,endpoint)
        lead_pilot.constrain(db,g,job,body)
        if not db.execute("""insert into engine_calls(workspace,run,ticket,unit,body)
             select %s,run,id,%s,%s from usage where run=%s and id=%s and endpoint=%s and status='uncertain'
             on conflict do nothing""",(ws,job["unit"],store.Jsonb(body),run,ticket,endpoint)).rowcount:
            raise Gap("Reservation already dispatched or missing.")


def preflight(ws,run):
    with store.tx(ws,worker=True) as db:
        g=lead_permit.get(db,run)
        if not g or not g.get("controlled"):
            raise Gap("Activate the sealed order on the recovery database first.")
        cfg=lead_permit.Config.model_validate(g["controlled"]["config"])
        lead_pilot.verify(g,cfg,False)
        totals(db,g)
        if not db.execute("""select 1 from budget where (blocked_until is null or blocked_until<=now())
            and has_table_privilege('snapshots','insert') and has_table_privilege('usage','insert')
            and has_table_privilege('engine_calls','insert') and has_table_privilege('companies','insert')
            and has_column_privilege('engine_grants','reserved','update')
            and current_setting('transaction_read_only')='off'
            and not exists(select 1 from jobs where run<>%s and state in ('queued','running'))""",
            (run,)).fetchone():
            raise Gap("Check storage permissions, other jobs and cooldown before dispatch.")
    with store.tx(ws) as db:
        if not db.execute("""select 1 from engine_pilot where id=%s and has_table_privilege('jobs','insert')
            and has_table_privilege('runs','insert') and has_table_privilege('snapshots','select')""",
            (run,)).fetchone():
            raise Gap("Check workspace and console access.")
    account.history()


def serve(provider,ws,run,check=False):
    from .lead_worker import step
    preflight(ws,run)
    provider.pilot_run=provider.controlled=run
    opening=read_balance(provider,ws,run)
    if opening["available"]<account.CAP-opening["reserved"]:
        raise Gap("Insufficient free headroom for the remaining pilot allowance.")
    print("Preflight passed.",opening,flush=True)
    if check:
        mark(ws,run,"checked","Start the protected worker to enable submission.")
        return
    mark(ws,run,"ready")
    while True:
        with store.tx(ws,worker=True) as db:
            g=lead_permit.get(db,run)
            lead_pilot.verify(g,lead_permit.Config.model_validate(g["controlled"]["config"]))
            totals(db,g)
            row=db.execute("select state from runs where id=%s",(run,)).fetchone()
        if row and row["state"] not in ("queued","running","paused"):
            info=read_balance(provider,ws,run)
            mark(ws,run,"closed","Order finished. Further dispatch is closed.",True)
            print("Closed.",info,flush=True)
            return
        if row and row["state"]!="paused" and step(run,provider):
            mark(ws,run,"ready")
            continue
        if time.monotonic()-provider.last_probe>120:
            read_balance(provider,ws,run)
        mark(ws,run,"ready")
        time.sleep(1)


def run(order,check=False):
    if order!=lead_pilot.selected():
        raise SystemExit("Explicit live authorization required.")
    ws=lead_pilot.workspace()
    with lock("research-worker") as held,account.exclusive():
        if not held:
            raise SystemExit("Worker already running.")
        provider=None
        issue="Worker stopped. Verify the database and protected launcher."
        try:
            secret=sys.stdin.buffer.read(513).decode("ascii").strip()
            if not secret.startswith("tvly-") or len(secret)>512:
                raise Gap("Protected credential unavailable.")
            provider=Tavily(secret,metered=True)
            del secret
            serve(provider,ws,order,check)
            return
        except Gap as exc:
            issue=str(exc)
        except Exception as exc:
            issue+=" ("+type(exc).__name__+")"
        finally:
            if provider:
                provider.client.close()
        try:
            mark(ws,order,"blocked",issue)
        except Exception:
            pass
        raise SystemExit(issue)
