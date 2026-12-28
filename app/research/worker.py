"""Run with python -m app.research.worker. Credentials arrive on a private stdin pipe."""
import argparse
import random
import sys
import time
from uuid import UUID
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Thread

import psycopg

from ..gpu import lock
from . import store
from .discovery import discover, extend
from .strategy import field_query, priorities
from .evidence import evaluate, REQUIRED
from .model import interpret
from .provider import Gap, Retry, Tavily, destination


def enrich(job,cfg,provider,profile,judge):
    """First inspect the discovery evidence. Spend a second batch only for priority sites."""
    rows=list(profile["seeds"])+[dict(r,resolved_subject=r.get("resolved_subject") or profile.get("legal") or profile["name"])
                                for r in profile.get("origins",[])]
    errors=[]
    audit=[]
    asked=[]
    cap=job["ceiling"]
    from .sources import select
    try:
        if cfg.commercial:
            from .commercial_sources import retrieve
            retrieve(provider,job,cfg,profile,rows,audit,asked)
        # Prefer an already located branch or event to a speculative query.
        elif not select(rows,profile,cfg)[0] or cap>=3 or (cap==2 and profile.get("priority")=="Priority"):
            supplement(job,cfg,provider,profile,rows,errors,asked,audit,1)
        else:
            supplement(job,cfg,provider,profile,rows,errors,asked,audit,0)
        if not cfg.commercial and cap>=4 and not errors and profile.get("priority")=="Priority":
            supplement(job,cfg,provider,profile,rows,errors,asked,audit,min(cap-3,2))
    except Retry:
        raise
    except Gap as exc:
        errors.append(str(exc))
    return dict(classify(profile,rows,cfg,judge,errors),followed_up=bool(asked),
                selection=audit,attempted_fields=asked,planned_queries=job.get("planned_queries",[]))


def supplement(job,cfg,provider,profile,rows,errors,asked=None,audit=None,count=1):
    from .sources import root,select
    asked=asked if asked is not None else []
    audit=audit if audit is not None else []
    targets=[f for f in priorities(profile,rows,cfg) if f not in asked][:count]
    try:
        for field in targets:
            asked.append(field)
            results=provider.request(job,"search",{"query":field_query(field,profile,cfg)})
            rows.extend(r for r in results if root(r["url"])==profile["id"])
        links,decisions=select(rows,profile,cfg)
        audit.extend(decisions)
        if links:
            time.sleep(cfg.domain_delay)
            pages=provider.request(job,"extract",{"urls":links})
            rows.extend(r for r in pages if r["url"] in links)
    except Retry:
        raise
    except Gap as exc:
        errors.append(str(exc))


def classify(profile,rows,cfg,judge,errors,*,provider=None,limit=8,cache=None):
    from .events import clues
    from .subjects import key as org_key
    if cfg.commercial:
        from . import extraction, pipeline
        if provider is None and judge is interpret:
            provider=extraction.Ollama()
        result=evaluate(profile,rows,cfg,None)
        audit=pipeline.extract(profile,rows,cfg,provider,limit,cache)
        pipeline.merge(result,audit)
    else:
        result=evaluate(profile,rows,cfg,judge)
    from .sources import canonical
    events={}
    full=set()
    for row in sorted(rows,key=lambda r:r["source"]!="extract"):
        for e in clues(row,cfg):
            if (e["employer"] and org_key(e["employer"])==org_key(profile.get("name") or profile.get("legal") or "")
                    and e["location"]=="city" and row["source"]=="extract"):
                e["confidence"]="Employer and locality identified"
                if any(c["field"]==e["kind"] and c["url"]==e["url"] and c["status"]=="supported"
                       and c.get("event")==e["date"] for c in result["claims"]):
                    e.update(lifecycle="Active buying signal",confidence="Supported dated company event")
            origin=(e["employer"],e["kind"],e["date"],e["location"],canonical(e["url"]))
            if e["employer"] and row["source"]=="search" and origin in full:
                continue
            if row["source"]=="extract":
                full.add(origin)
            key=origin+(" ".join(e["excerpt"].casefold().split()),)
            events.setdefault(key,e)
    from .context import role_hints
    result["role_hints"]=role_hints(rows,profile,cfg)
    result["events"]=list(events.values())[:40]
    result["errors"]=list(dict.fromkeys(errors))
    result["pages"]=[{k:r[k] for k in ("url","title","published","retrieved","source")}
                     for r in rows if r["source"]=="extract"]
    return result


def beat(job,stop):
    while not stop.wait(20):
        try:
            with store.tx(worker=True) as db:
                store.guard(db,job,True)
        except (store.Stale,psycopg.Error,OSError):
            return


def process(job,provider,judge=interpret):
    cfg=store.Settings.model_validate(job["config"])
    if job.get("unit","").startswith("verify-") or job.get("unit","").startswith("workforce-") and job["unit"][10:].isdigit():
        raise Gap("Supervised allocation only. Reconcile interrupted order.")
    if cfg.commercial and provider is not None and getattr(provider,"pilot_run",None)!=job["run"]:
        raise Gap("No approved worker for this commercial run.")
    if job["attempts"]>3:
        store.finish(job,"failed","Recovery limit reached.")
        return
    if job["unit"]=="extend":
        with store.tx(job["workspace"],worker=True) as db:
            previous=db.execute("""select profile,j.state from companies c join jobs j on
                 c.run=j.run and j.unit=c.identity where c.run=%s""",(job["run"],)).fetchall()
        missing=cfg.target-sum(r["state"]!="cancelled" for r in previous)
        profiles=extend(job,cfg,provider,[r["profile"] for r in previous],missing) if missing>0 else []
        store.finish(job,"completed" if len(profiles)>=missing else "partial",profiles=profiles)
    elif job["unit"]=="discover":
        profiles=discover(job,cfg,provider)
        store.finish(job,"completed" if len(profiles)==cfg.target else "partial",
                     "" if len(profiles)==cfg.target else "Fewer distinct sites than requested.",profiles=profiles)
    else:
        with store.tx(job["workspace"],worker=True) as db:
            job["has_snapshot"]=bool(db.execute("select 1 from snapshots where run=%s and identity=%s",
                    (job["run"],job["unit"])).fetchone())
            profile=db.execute("select profile from companies where run=%s and identity=%s",
                               (job["run"],job["unit"])).fetchone()["profile"]
        job["ceiling"]=min(profile.get("ceiling",cfg.standard_ceiling),cfg.priority_ceiling)
        if profile.get("parent"):
            from .recovery import retained, focus
            rows=retained(job,profile)
            errors=[]
            if "focus" in profile or "passages" in profile:
                if provider is None:
                    raise Gap("Online pass requires the dedicated worker.")
                if cfg.commercial and "focus" in profile:
                    from .commercial_sources import retrieve
                    job["parent"]=UUID(profile["parent"])
                    job["attempted_fields"]=[]
                    try:
                        retrieve(provider,job,cfg,profile,rows,[],job["attempted_fields"])
                    except Retry:
                        raise
                    except Gap as exc:
                        errors.append(str(exc))
                else:
                    focus(job,cfg,provider,profile,rows,errors)
            doc=classify(profile,rows,cfg,judge,errors)
            doc.update(reassessed=True,followed_up="focus" in profile)
            if "attempted_fields" in job:
                doc.update(attempted_fields=job["attempted_fields"],planned_queries=job.get("planned_queries",[]))
        elif job["message"].startswith(("Focus","Verify")):
            with store.tx(job["workspace"],worker=True) as db:
                retained=db.execute("select response from usage where run=%s and status='ok' order by id",
                                    (job["run"],)).fetchall()
            rows=profile.get("origins",[])+[r for p in retained for r in p["response"] if ".".join(
                    destination(r["url"]).split(".")[-2:])==profile["id"]]
            errors=[]
            if job["message"].startswith("Verify"):
                from .verify import corroborate
                corroborate(job,cfg,provider,profile,rows,errors)
            else:
                supplement(job,cfg,provider,profile,rows,errors)
            doc=classify(profile,rows,cfg,judge,errors)
            doc["reassessed"]=True
            doc["followed_up"]=True
            doc["verified_pass"]=job["message"].startswith("Verify")
        else:
            doc=enrich(job,cfg,provider,profile,judge)
        missing=set(REQUIRED)-{c["field"] for c in doc["claims"] if c["status"]=="supported"
                               and (c["field"]!="buyer" or c.get("relevant"))}
        state="partial" if doc["errors"] or not doc["pages"] else "review" if missing else "completed"
        store.finish(job,state," ".join(doc["errors"]),document=doc)


def step(provider,judge=interpret,first=None,only=None):
    job=store.claim(first,only)
    if not job:
        return False
    stop=Event()
    Thread(target=beat,args=(job,stop),daemon=True).start()
    try:
        try:
            process(job,provider,judge)
        except Retry as exc:
            delay=max(exc.wait,2**job["attempts"]+random.random())
            prefix=next((x+" · " for x in ("Focus","Verify") if job["message"].startswith(x)),"")
            store.finish(job,"queued" if job["attempts"]<3 else "partial",prefix+str(exc),delay=delay)
        except Gap as exc:
            store.finish(job,"partial",str(exc))
        except (ValueError,TypeError,KeyError,IndexError):
            store.finish(job,"failed","Invalid input. Review the research configuration.")
    except store.Stale:
        pass
    finally:
        stop.set()
    return True


def run(provider,drain,first,only=None):
    while True:
        try:
            if not step(provider,first=first,only=only):
                if drain:
                    return
                time.sleep(2)
        except (psycopg.Error,OSError):
            if drain:
                raise
            time.sleep(5)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--balance",action="store_true")
    parser.add_argument("--pilot",action="store_true")
    parser.add_argument("--slot",type=int,choices=range(1,5))
    parser.add_argument("--market",type=int,choices=range(1,31))
    parser.add_argument("--verify",type=int,choices=range(1,46))
    parser.add_argument("--workforce",type=int,choices=range(1,31))
    parser.add_argument("--focus",type=int,choices=range(1,19))
    parser.add_argument("--run",type=UUID)
    parser.add_argument("--first-five",action="store_true")
    parser.add_argument("--drain",action="store_true",help="Stop when no jobs are ready")
    args=parser.parse_args()
    if store.DB!="bb_s3":
        raise SystemExit("Live worker disabled in staging.")
    key=sys.stdin.buffer.read(513).decode("ascii")
    if not key.startswith("tvly-") or len(key)>512:
        raise SystemExit("Use the local worker launcher.")
    with lock("research-worker") as owner:
        if not owner:
            raise SystemExit("Research worker already running.")
        provider=Tavily(key,metered=True)
        try:
            if args.verify:
                from .verification import execute
                if not args.run or args.balance or args.pilot or args.drain or args.slot or args.market or args.first_five or args.focus or args.workforce:
                    raise SystemExit("Specify just one supervised batch.")
                execute(provider,args.run,args.verify)
                return
            if args.balance:
                with store.tx(worker=True) as db:
                    active=db.execute("select to_regclass('research.verification') t").fetchone()["t"]
                if active:
                    from .verification import observe
                    observe(provider)
                    return
            if args.workforce:
                from .workforce_first import execute
                if not args.run or args.balance or args.pilot or args.drain or args.slot or args.market or args.first_five or args.focus:
                    raise SystemExit("Specify just one supervised workforce order.")
                execute(provider,args.run,args.workforce)
                return
            if args.focus:
                from .focus import execute
                if not args.run or args.balance or args.pilot or args.drain or args.slot or args.market or args.first_five:
                    raise SystemExit("Specify just one supervised enrichment order.")
                execute(provider,args.run,args.focus)
                return
            if args.market:
                from .market import execute
                if not args.run or args.balance or args.pilot or args.drain or args.slot:
                    raise SystemExit("Specify just one supervised discovery batch.")
                execute(provider,args.run,args.market)
                return
            if args.slot:
                from .validation import execute
                if not args.run or args.balance or args.pilot or args.drain:
                    raise SystemExit("Specify just one bound employer and run.")
                execute(provider,args.run,args.slot)
                return
            if args.balance or args.pilot:
                from .pilot import probe, supervise
                if args.balance:
                    probe(provider)
                elif args.run:
                    supervise(provider,args.run,step)
                else:
                    raise SystemExit("Specify one approved run.")
                return
            with ThreadPoolExecutor(max_workers=2) as pool:
                tasks=[pool.submit(run,provider,args.drain or args.first_five,5 if args.first_five else None,args.run) for _ in range(2)]
                for task in tasks:
                    task.result()
        finally:
            provider.client.close()


if __name__=="__main__":
    main()
