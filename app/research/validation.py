"""Single-use supervised lane. Each invocation can start just one prebound unit."""
from hashlib import sha256
import json
import re
import time
from threading import Event, Thread

from . import store
from .planning import validation_queries
from .provider import Gap
from .sources import root, select
from .pilot import available


KINDS=("hq","office","print","plant")
CAPS=(10,10,8,8)


def inputs():
    return store.PRIVATE/"validation.json"


def ledger(db,run,reserved):
    row=db.execute("""select b.reserved,b.ceiling,p.reserved extra,p.closed,
        (select count(*) from usage) tickets,
        (select sum(measured) from usage) measured,
        (select sum(measured) from usage where run is distinct from %s) prior,
        (select count(*) from usage where run=%s and (status<>'ok' or measured is null)) problems
        from budget b cross join pilot p""",(run,run)).fetchone()
    if (not row or (row["reserved"],row["ceiling"],row["extra"],row["closed"],row["prior"])!=(146,146,14,True,135)
            or row["tickets"]!=160+reserved or row["problems"] or not 0<=reserved<=36):
        raise Gap("Validation accounting mismatch.")
    return row


def reconcile(db,report):
    v=db.execute("select * from validation").fetchone()
    row=ledger(db,v["run"],v["reserved"])
    balance=available(report,row["tickets"],row["measured"])
    print("Account",report["account"]["plan_usage"],"key",report["key"]["usage"],
          "conservative",balance,"new",v["reserved"],"closed",v["closed"],flush=True)
    return balance


def permit(provider,job):
    if not provider.metered or provider.pilot_run!=job["run"]:
        raise Gap("Invalid validation worker.")
    if provider.allowance<=0 or time.monotonic()>=provider.valid_until:
        from .pilot import probe
        balance=probe(provider)
        with store.tx(worker=True) as db:
            v=db.execute("select reserved from validation where run=%s and not closed",(job["run"],)).fetchone()
        if not v or balance<800+36-v["reserved"]:
            raise Gap("Insufficient protected balance.")
        provider.allowance=min(5,balance-800)
        provider.valid_until=time.monotonic()+120
    if provider.allowance<=0:
        raise Gap("Protected balance reached.")
    provider.allowance-=1


def ticket(db,job):
    # Called under the same budget and job locks as the company counter and usage insert.
    v=db.execute("""select * from validation where run=%s and slot=%s and not closed
                   and reserved<36 for update""",(job["run"],job["validation"])).fetchone()
    if not v or not 1<=v["slot"]<=4:
        raise Gap("Closed or incorrect validation slot.")
    ledger(db,v["run"],v["reserved"])
    result=db.execute("""update validation set reserved=reserved+1 where exists (
        select 1 from companies c join jobs j on j.run=c.run and j.unit=c.identity
        where c.run=validation.run and j.id=%s and c.identity=%s
        and (c.profile->>'slot')::int=validation.slot and (c.profile->>'reserved')::int<=%s)""",
        (job["id"],job["unit"],CAPS[v["slot"]-1]))
    if result.rowcount!=1:
        raise Gap("Employer limit or binding mismatch.")


def start(run,slot):
    raw=inputs().read_bytes()
    records=json.loads(raw)
    if len({r["id"] for r in records})!=4 or len(records)!=4:
        raise Gap("Expected four distinct employers.")
    item=records[slot-1]
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    with store.tx(ws,worker=True) as db:
        v=db.execute("""update validation set slot=slot+1 where run=%s and not closed
          and slot=%s and digest=%s returning reserved""",(run,slot-1,sha256(raw).hexdigest())).fetchone()
        if not v or db.execute("select 1 from jobs where state in ('queued','running')").fetchone():
            raise Gap("Check authorization, sequence or active jobs.")
        ledger(db,run,v["reserved"])
        profile=dict(id=item["id"],name=item["name"],domain_basis=item["basis"],seeds=[],
                     slot=slot,previously_seen=True,ceiling=CAPS[slot-1])
        db.execute("insert into companies values(%s,%s,%s,%s)",(ws,run,item["id"],store.Jsonb(profile)))
        db.execute("insert into jobs(workspace,run,unit) values(%s,%s,%s)",(ws,run,item["id"]))
        db.execute("update runs set state='queued' where id=%s and workspace=%s",(run,ws))
    return profile,item["history"]


def cycle(provider,job,profile,history):
    from .worker import classify
    from .ranking import rank
    cfg=store.Settings.model_validate(job["config"])
    slot=job["validation"]
    if (not cfg.commercial or job["unit"]!=profile["id"] or
            root(profile["domain_basis"])!=profile["id"] or not history):
        raise Gap("Check employer binding.")
    rows=list(history)
    audit=[]
    queries=[]
    asked=[]
    def assess():
        doc=classify(profile,rows,cfg,None,[])
        doc.update(planned_queries=queries,attempted_fields=asked,selection=audit)
        row=dict(name=profile["name"],domain=profile["id"],domain_basis=profile["domain_basis"],id=None,document=doc)
        rank(dict(rows=[row],run=dict(id=job["run"],config=job["config"])))
        return doc,row["commercial"]
    doc,p=assess()
    if p["research"]["hold"] or not p["resolved"]:
        raise Gap("Review employer suitability.")
    target=dict(p,name=profile["name"])
    token=re.sub(r"[^a-z0-9]","",profile["id"].split(".")[0])
    if len(token)<=3:
        token=re.sub(r"[^a-z0-9]","",profile["name"].casefold())
    misses=0
    for group in validation_queries(target,cfg,KINDS[slot-1]):
        if p["research"]["hold"]:
            break
        known={x["category"] for x in p["research"]["categories"] if x["status"]=="Supported"}
        candidates=[]
        for field,query in group:
            if field in known:
                continue
            hits=provider.request(job,"search",{"query":query})
            queries.append(query)
            asked.append(field)
            matched=[]
            for r in hits:
                text=re.sub(r"[^a-z0-9]","",(r["title"]+" "+r["text"]).casefold())
                if root(r["url"])==profile["id"]:
                    matched.append(r)
                elif token and token in text:
                    matched.append(dict(r,resolved_subject=True))
            misses=0 if matched else misses+1
            if misses>=2:
                raise Gap("Repeated employer mismatch.")
            rows.extend(matched)
            candidates.extend(matched)
        known_pages=[r for r in rows if r["source"]=="extract"]
        links,decisions=select(known_pages+candidates,profile,cfg)
        audit.extend(decisions)
        if links:
            time.sleep(cfg.domain_delay)
            pages=provider.request(job,"extract",{"urls":links})
            for page in pages:
                if page["url"] in links:
                    title=next(r["title"] for r in candidates if r["url"]==page["url"])
                    rows.append(dict(page,title=title))
        doc,p=assess()
    return doc


def close(run):
    with store.tx(worker=True) as db:
        db.execute("update validation set closed=true where run=%s",(run,))
        if db.execute("""update jobs set state='cancelled',token=null where run=%s
                     and state in ('queued','running')""",(run,)).rowcount:
            db.execute("update runs set state='partial' where id=%s",(run,))


def execute(provider,run,slot):
    from .worker import beat
    profile,history=start(run,slot)
    stop=Event()
    try:
        job=store.claim(only=run)
        if not job or job["unit"]!=profile["id"] or job["attempts"]!=1:
            raise Gap("Check validation lease.")
        job.update(validation=slot,ceiling=CAPS[slot-1])
        provider.pilot_run=run
        Thread(target=beat,args=(job,stop),daemon=True).start()
        doc=cycle(provider,job,profile,history)
        store.finish(job,"review",document=doc)
        print("Review checkpoint",slot,len(doc["planned_queries"]),"queries",len(doc["pages"]),"total pages")
    except BaseException:
        close(run)
        raise
    finally:
        stop.set()
        provider.pilot_run=None
    if slot==4:
        close(run)
