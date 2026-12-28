"""Separate supervised enrichment. Each worker invocation is one bounded operator order."""
import json
from threading import Thread, Event
import time

from . import store
from .discovery import cities
from .pilot import available
from .provider import Gap, destination


def ledger(db):
    f=db.execute("select * from focus").fetchone()
    n=len(f["requests"])
    r=db.execute("""select b.reserved,b.ceiling,p.reserved first,p.closed one,v.reserved second_count,
        v.closed two,m.reserved third_count,m.closed three,(select count(*) from usage) tickets,
        (select sum(measured) from usage) measured,
        (select sum(measured) from usage where run is distinct from %s) prior,
        (select count(*) from usage where run=%s and (status<>'ok' or measured is null)) problems
        from budget b cross join pilot p cross join validation v cross join market m""",(f["run"],f["run"])).fetchone()
    if (not r or tuple(r[k] for k in ("reserved","ceiling","first","one","second_count","two","third_count","three"))
            !=(146,146,14,True,36,True,20,True) or r["prior"]!=188 or r["tickets"]!=216+n
            or r["problems"] or not 0<=n<=18 or r["measured"]>188+n):
        raise Gap("Unexpected or unresolved enrichment ledger")
    return f,r


def reconcile(db,report):
    f,r=ledger(db)
    left=available(report,r["tickets"],r["measured"])
    print("Free plan",report["account"]["plan_limit"],"paygo",report["account"]["paygo_usage"],
          "account",report["account"]["plan_usage"],"key",report["key"]["usage"],"key limit",report["key"]["limit"],
          "balance",left,"focus",len(f["requests"]),"closed",f["closed"],flush=True)
    return left


def check(f,slot,direct=False):
    if (type(slot)!=int or len(f["targets"])!=6 or f["closed"] or
            not (f["stage"]-1)*3<slot<=f["stage"]*3 or (f["stage"]==2 and not f["decision"])):
        raise Gap("Closed or incorrect enrichment stage")
    history=f["direct" if direct else "requests"]
    limit=6 if direct else 3
    if len(history)>=6*limit or sum(x["slot"]==slot for x in history)>=limit:
        raise Gap("Employer or overall limit reached")
    return f["targets"][slot-1]


def permit(provider,job):
    from .pilot import probe
    if not provider.metered or provider.pilot_run!=job["run"] or not job["config"]["commercial"]:
        raise Gap("Check free allowance or worker")
    if provider.allowance<=0 or time.monotonic()>=provider.valid_until:
        balance=probe(provider)
        if balance<763:
            raise Gap("Check free allowance")
        provider.allowance=min(3,balance-762)
        provider.valid_until=time.monotonic()+90
    provider.allowance-=1


def ticket(db,job,endpoint,digest):
    f=db.execute("select * from focus where run=%s for update",(job["run"],)).fetchone()
    if not f or len(f["requests"])!=job["position"] or job["unit"]!="focus-"+str(job["position"]):
        raise Gap("Stale order")
    check(f,job["focus"])
    ledger(db)
    action=dict(job["dispatch"],slot=job["focus"],digest=digest,endpoint=endpoint)
    db.execute("update focus set requests=requests||%s where run=%s",(store.Jsonb([action]),job["run"]))


def hits(db,f,slot):
    rows=[]
    for a,t in zip(f["requests"],db.execute("select digest,response from usage where run=%s order by id",
                                           (f["run"],)),strict=True):
        if a["digest"]!=t["digest"]:
            raise Gap("Request sequence mismatch")
        if a["slot"]==slot:
            rows.extend(t["response"] or [])
    return rows


def order(f,slot,cfg,choice,rows):
    target=check(f,slot)
    name=target["employer"]
    local=cities(cfg.city)[1] if len(cities(cfg.city))>1 else cfg.city
    # Foreign legal suffixes in global directories can hide the actual local operator.
    brand=name.removesuffix(", Inc.")
    prefix=f'"{brand}" {local}'
    templates={
        "identity":prefix+" Impressum Kontakt Hauptsitz Adresse Unternehmen Standorte",
        "scale":prefix+f' "in {local}" Mitarbeiter am Standort Büro Beschäftigte Hauptsitz',
        "local":prefix+f' "am Standort {local}" Mitarbeiter Beschäftigte Zentrale Büro',
        "hq":prefix+" headquarters employees based in "+cfg.city+" office team staff",
        "office":prefix+" Büro Mitarbeiter Hauptsitz Arbeitgeber Benefits hybrides Arbeiten Kantine",
        "city":prefix+" Beschäftigte Mitarbeiter am Standort Zentrale Neubau Mitarbeiterrestaurant",
        "team":prefix+" Karriere Team Arbeitgeber Mitarbeiter Benefits Standorte Jobs",
    }
    if isinstance(choice,str) and choice in templates:
        payload=dict(query=templates[choice])
        if any(a.get("query")==payload["query"] for a in f["requests"]):
            raise Gap("Already requested")
        return payload
    if isinstance(choice,list) and 1<=len(choice)<=5 and all(type(i)==int and 0<=i<len(rows) for i in choice):
        urls=[rows[i]["url"] for i in choice]
        used={url for a in f["requests"] for url in a.get("urls",[])}|{a["url"] for a in f["direct"]}
        if len(set(urls))==len(urls) and not used.intersection(urls) and all(map(destination,urls)):
            return dict(urls=urls)
    raise Gap("Use one query intent or retained search positions")


def advance(run,checks):
    """Validate the operator's A decision against immutable extracts, then unlock B only."""
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    with store.tx(ws,worker=True) as db:
        f=db.execute("""select f.* from focus f join runs r on r.id=f.run where f.run=%s
                     and r.workspace=%s for update of f""",(run,ws)).fetchone()
        if not f or f["closed"] or f["stage"]!=1 or len(checks)!=3:
            raise Gap("No pending checkpoint")
        ledger(db)
        validate_checkpoint(checks,[hits(db,f,i) for i in range(1,4)])
        db.execute("update focus set decision=%s,stage=2 where run=%s",(store.Jsonb(checks),run))


def validate_checkpoint(checks,groups):
    workplaces=set()
    observations=0
    for c,rows in zip(checks,groups,strict=True):
        if not c.get("identity_checked") or not c.get("reason") or not rows:
            raise Gap("Identity assessment required")
        if not c.get("workplace"):
            continue
        site=rows[c["source"]]
        imprint=rows[c["imprint"]]
        if (site["source"]!="extract" or imprint["source"]!="extract" or not c.get("legal")
                or c["workplace"] not in site["text"] or c["legal"] not in imprint["text"]):
            raise Gap("Unbound workplace")
        workplaces.add(destination(site["url"]))
        if c.get("local"):
            row=rows[c["staff_source"]]
            if (row["source"]!="extract" or c["local"] not in row["text"] or
                    c["legal"] not in row["text"] or not c.get("postal") or
                    c["postal"] not in row["text"] or c["postal"] not in site["text"]
                    or not any(x in c["local"].lower() for x in ("standort","at this site","at this office"))):
                raise Gap("Explicit local evidence required")
            observations+=1
    if len(workplaces)<2 or not observations:
        raise Gap("Stage A did not meet workplace and local scale requirements")


def publish_review(run,reviews):
    """Rebuild from the closed ledger, preserving exact excerpts and isolating assisted notes."""
    from .worker import classify
    from .sources import root
    from .evidence import HOSTILE
    from hashlib import sha256
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    with store.tx(ws,worker=True) as db:
        f=db.execute("""select f.*,r.config from focus f join runs r on f.run=r.id where f.run=%s
            and r.workspace=%s and f.closed for update of f""",(run,ws)).fetchone()
        if (not f or db.execute("select 1 from companies where run=%s",(run,)).fetchone()
                or any(d["state"]=="pending" for d in f["direct"])):
            raise Gap("A closed, unpublished review is required")
        ledger(db)
        cfg=store.Settings.model_validate(f["config"])
        slots={x["slot"] for x in f["requests"]}
        if set(reviews)!=slots:
            raise Gap("Review every investigated employer")
        for slot,review in reviews.items():
            rows=hits(db,f,slot)+[a["page"] for a in f["direct"] if "page" in a and a["slot"]==slot]
            target=f["targets"][slot-1]
            basis=rows[review["origin"]]["url"]
            profile=dict(name=target["employer"],id=root(basis),seeds=[],domain_basis=basis,
                         previously_seen=True,slot=slot,reserved=sum(a["slot"]==slot for a in f["requests"]))
            if not profile["id"] or review["name"] not in rows[review["origin"]]["text"]:
                raise Gap("Check exact employer and website")
            doc=classify(profile,rows,cfg,None,[])
            profile["name"]=review["name"]
            brief={k:review[k] for k in ("conclusion","next","scoring","hold")}
            brief["findings"]=[]
            for entry in review["findings"]:
                page=rows[entry["index"]]
                excerpt=entry["excerpt"]
                if not excerpt or len(excerpt)>560 or excerpt not in page["text"] or HOSTILE.search(excerpt):
                    raise Gap("Check passage")
                item={k:entry[k] for k in ("field","value","basis","excerpt")}
                item.update({k:page[k] for k in ("url","published","retrieved")})
                item["method"]=page.get("provenance","Tavily "+page["source"])
                brief["findings"].append(item)
                field=entry.get("support")
                if not field:
                    continue
                span=entry["span"]
                if (field not in ("industry","legal","buyer") or not span or span not in excerpt
                        or page["source"]!="extract" or root(page["url"])!=profile["id"]
                        or HOSTILE.search(page["text"]) or (field=="legal" and span!=profile["name"])):
                    raise Gap("Only supported first-party fields may enter scoring")
                claim=dict(item,field=field,span=span,reason="Assisted review · "+item["basis"],
                           title=page["title"],source="extract",status="supported",provenance="Assisted review",
                           ref=sha256((page["url"]+excerpt+field+span).encode()).hexdigest()[:16])
                if field=="legal":
                    claim.update(value=span)
                if field=="buyer":
                    role=entry["role"]
                    import re
                    if (not role or role not in excerpt
                            or not re.search(r"(?i)\b(people|workplace|office|facilities|procurement|HR|personal)\b",role)
                            or not page["url"].rstrip("/").endswith(("/company","/team","/management"))):
                        raise Gap("Check roster")
                    claim.update(value=span+" · "+role,person=span,role=role,employer=profile["name"],
                                 scope="company",direct=True,authority="Unconfirmed",relevant=True,
                                 current_role=True,strong=True,department=entry["department"])
                doc["claims"].append(claim)
            doc.update(briefing=brief,planned_queries=[a["query"] for a in f["requests"]
                       if a["slot"]==slot and "query" in a],attempted_fields=["identity","address","local"])
            db.execute("insert into companies values(%s,%s,%s,%s)",(ws,run,profile["id"],store.Jsonb(profile)))
            db.execute("""insert into snapshots(workspace,run,identity,document,edition)
                          values(%s,%s,%s,%s,1)""",(ws,run,profile["id"],store.Jsonb(doc)))
        db.execute("update runs set state='review' where id=%s",(run,))


def close(run):
    with store.tx(worker=True) as db:
        if not db.execute("update focus set closed=true where run=%s returning run",(run,)).fetchone():
            raise Gap("Missing allocation")
        if db.execute("""update jobs set state='cancelled',token=null where run=%s
                      and state in ('queued','running')""",(run,)).rowcount:
            db.execute("update runs set state='partial' where id=%s",(run,))


def execute(provider,run,batch):
    from .worker import beat
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    actions=json.loads((store.PRIVATE/f"focus-{run}-{batch}.json").read_bytes())
    if not isinstance(actions,list) or not 1<=len(actions)<=3:
        raise Gap("Bounded order required")
    provider.pilot_run=run
    provider.allowance=0
    try:
        for i,(slot,choice) in enumerate(actions):
            pos=batch-1+i
            with store.tx(ws,worker=True) as db:
                f=db.execute("select * from focus where run=%s for update",(run,)).fetchone()
                if not f or len(f["requests"])!=pos or db.execute(
                        "select 1 from jobs where state in ('queued','running')").fetchone():
                    raise Gap("Unexpected order or active job")
                ledger(db)
                cfg=store.Settings.model_validate(db.execute("select config from runs where id=%s and workspace=%s",
                                                            (run,ws)).fetchone()["config"])
                action=order(f,slot,cfg,choice,hits(db,f,slot))
                unit="focus-"+str(pos)
                db.execute("update runs set state='queued' where id=%s",(run,))
                db.execute("insert into jobs(workspace,run,unit) values(%s,%s,%s)",(ws,run,unit))
            stop=Event()
            try:
                job=store.claim(only=run)
                if not job or job["unit"]!=unit or job["attempts"]!=1:
                    raise Gap("Enrichment lease unavailable")
                Thread(target=beat,args=(job,stop),daemon=True).start()
                job.update(focus=slot,position=pos,dispatch=action)
                if "urls" in action:
                    time.sleep(cfg.domain_delay)
                provider.request(job,"search" if "query" in action else "extract",action)
                if not job["request_stats"]["reserved"]:
                    raise Gap("Unexpected cache hit")
                store.finish(job,"review")
            finally:
                stop.set()
            print("Enrichment checkpoint",pos+1,flush=True)
    except BaseException:
        close(run)
        raise
    finally:
        provider.pilot_run=None
