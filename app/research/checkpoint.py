"""Operator-only recovery of missed evidence. Reuse scoped discovery, never replay uncertain queries."""
import argparse
from uuid import UUID

from . import store
from .strategy import resolve


def recover(run, rescreen=False, verify=False):
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    with store.tx(ws,worker=True) as db:
        row=db.execute("select * from runs where id=%s and workspace=%s for update",(run,ws)).fetchone()
        if not row or row["state"]=="cancelled":
            raise ValueError("Unavailable run")
        jobs=db.execute("select * from jobs where run=%s order by id for update",(run,)).fetchall()
        if any(j["state"]=="running" for j in jobs):
            raise ValueError("Wait for a checkpoint")
        cfg=store.Settings.model_validate(row["config"])
        if verify:
            result=db.execute("""update jobs set state='queued',message='Targeted verification'
                where run=%s and state='partial' and unit!='discover' and attempts<3""",(run,))
            print("Targeted jobs",result.rowcount)
        if rescreen:
            pages=db.execute("""select response from usage where run=%s and endpoint='search' and status='ok'
                  order by id limit 9""",(run,)).fetchall()
            options,_=resolve([r for p in pages for r in p["response"]],cfg,{},None,limit=0)
            valid={p["id"] for p in options if not p["ambiguous"]}
            used=set()
            for j in jobs[1:]:
                if j["unit"] not in valid and j["state"]=="queued":
                    db.execute("update jobs set state='cancelled',message='Screened out' where id=%s",(j["id"],))
                elif j["message"]!="Screened out":
                    used.add(j["unit"])
            for p in options:
                if len(used)>=cfg.target:
                    break
                if p["id"] in used or p["ambiguous"]:
                    continue
                args=(ws,run,p["id"])
                db.execute("insert into companies values(%s,%s,%s,%s) on conflict do nothing",(*args,store.Jsonb(p)))
                db.execute("insert into jobs(workspace,run,unit) values(%s,%s,%s) on conflict do nothing",args)
                used.add(p["id"])
            print("Screened candidates",len(used))
            if len(used)<cfg.target:
                db.execute("insert into jobs(workspace,run,unit) values(%s,%s,'extend') on conflict do nothing",(ws,run))
        db.execute("""update runs set state='queued' where id=%s and exists
                   (select from jobs where run=%s and state='queued')""",(run,run))


def reassess(run):
    """Append a fresh interpretation from the same run's retained paragraphs, without network search."""
    from .worker import classify,interpret,destination
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    with store.tx(ws,worker=True) as db:
        cfg=store.Settings.model_validate(db.execute("select config from runs where id=%s and workspace=%s",
                                                  (run,ws)).fetchone()["config"])
        targets=db.execute("""select distinct on (identity) identity,profile,s.id,s.edition,s.document
            from companies join snapshots s using(workspace,run,identity) where run=%s order by identity,edition desc""",
            (run,)).fetchall()
        pages=db.execute("select response from usage where run=%s and status='ok' order by id",(run,)).fetchall()
    for t in targets:
        domain=t["identity"]
        previous=t["document"]
        allowed={p["url"] for p in previous["pages"]}
        rows=[r for p in pages for r in p["response"] if ".".join(destination(r["url"]).split(".")[-2:])==domain
              or (r["source"]=="extract" and r["url"] in allowed)]
        doc=classify(t["profile"],rows,cfg,interpret,[])
        doc["reassessed"]=True
        doc["verified_pass"]=previous.get("verified_pass",False)
        doc["followed_up"]=previous.get("followed_up",False)
        with store.tx(ws,worker=True) as db:
            db.execute("""insert into snapshots(workspace,run,identity,document,edition)
                values(%s,%s,%s,%s,%s)""",(ws,run,domain,store.Jsonb(doc),t["edition"]+1))


def focus(run):
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    with store.tx(ws,worker=True) as db:
        current=db.execute("select state from runs where id=%s and workspace=%s for update",(run,ws)).fetchone()
        if not current or current["state"] not in ("review","partial","completed"):
            raise ValueError("Wait for a completed pilot.")
        changed=db.execute("""update jobs j set message='Focus',attempts=0,state='queued'
            where run=%s and state in ('review','partial') and unit not in ('extend','discover')
            and not exists(select from snapshots s where s.run=j.run and s.identity=j.unit
                and s.document ? 'followed_up')""",(run,))
        if changed.rowcount:
            db.execute("update runs set state='queued' where id=%s",(run,))
        print("Companies for targeted review",changed.rowcount)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("run",type=UUID)
    parser.add_argument("--rescreen",action="store_true")
    parser.add_argument("--verify",action="store_true")
    parser.add_argument("--reassess",action="store_true")
    parser.add_argument("--focus",action="store_true")
    args=parser.parse_args()
    if args.focus:
        focus(args.run)
    elif args.reassess:
        reassess(args.run)
    else:
        recover(args.run,args.rescreen,args.verify)
