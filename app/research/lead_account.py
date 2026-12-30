"""One free account, one allocation. Never release a historical or unmeasured ticket."""
import time
from contextlib import contextmanager

from psycopg import connect
from psycopg.rows import dict_row

from ..gpu import lock
from . import store, verification
from .pilot import available
from .provider import Gap

POLICY="8.2B.1"
FLOOR=100
CAP=25
PRIOR=285
MEASURED=250


def archive():
    if store.DB!="bb_s82_stage" or store.PORT!=54329 or store.PRIVATE.parents[1].name!="S82-Development":
        raise Gap("Select the isolated recovery worktree and database.")
    return store.PRIVATE.parents[2]


@contextmanager
def exclusive():
    with lock(str(archive()/"research-worker")) as owner:
        if not owner:
            raise Gap("Shared account busy. Stop the other worker first.")
        yield


def history(*, inventory=False):
    root=archive()
    with connect(host="127.0.0.1",port=54322,dbname="bb_s3",user="bb_s3_worker",
                 password=(root/"bb_s3"/"worker").read_text(),connect_timeout=3,
                 options="-c search_path=research,pg_catalog -c statement_timeout=6000 "
                         "-c default_transaction_read_only=on -c timezone=UTC",row_factory=dict_row) as db:
        db.execute("set transaction isolation level repeatable read, read only")
        gate,r=verification.ledger(db,offline=True,archive=root)
        if (not gate["closed"] or verification.delay(gate,time.time()) or
                (r["tickets"],r["measured"])!=(PRIOR,MEASURED) or
                db.execute("select 1 from jobs where state in ('queued','running','paused')").fetchone()):
            raise Gap("Operational ledger changed or busy. Reconcile before activation.")
        if inventory:
            db.execute("select set_config('app.workspace',%s,true)",((root/"bb_s3"/"operator").read_text().strip(),))
            counts=db.execute("""select status,measured,count(*) n from usage
                group by status,measured order by 1,2""").fetchall()
            tables={}
            for table in ("usage","runs","companies","jobs","snapshots"):
                tables[table]=db.execute(f"""select count(*) n, md5(string_agg(h,'' order by h)) checksum
                    from (select md5(row_to_json(t)::text) h from {table} t) q""").fetchone()
            return dict(tables=tables,breakdown=counts,closed=True,read_only=True)


def reconcile(report,reserved,spent):
    if not (type(reserved) is int and type(spent) is int and 0<=spent<=reserved<=CAP):
        raise Gap("Invalid cumulative allocation.")
    safe=available(report,PRIOR+reserved,MEASURED+spent)
    a,k=report["account"],report["key"]
    if ("paygo_limit" not in a or a["paygo_limit"] not in (0,None)
            or any(a.get(f,False) is not False for f in ("auto_topup","auto_recharge","paygo_enabled",
                "pay_as_you_go_enabled","auto_recharge_enabled","auto_topup_enabled"))
            or not 251<=a["plan_usage"]<=251+reserved or not 248<=k["usage"]<=248+reserved):
        raise Gap("Plan, billing or shared usage changed. Check account controls.")
    # A lagging provider counter cannot release any part of this allocation.
    if k["limit"] is not None:
        safe=min(safe,k["limit"]-248-reserved)
    if safe<FLOOR:
        raise Gap("Insufficient protected free balance.")
    return dict(plan=a["current_plan"],limit=a["plan_limit"],account=a["plan_usage"],
                key=k["usage"],key_limit=k["limit"],paid=a["paygo_usage"],paid_limit=a["paygo_limit"],
                provider=1000-a["plan_usage"],safe=safe,reserved=reserved,spent=spent,
                available=min(CAP-reserved,safe-FLOOR))
