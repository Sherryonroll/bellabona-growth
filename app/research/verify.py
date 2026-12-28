"""Capped secondary-source checks for local sites with missing evidence."""
import re
import time

from . import store
from .discovery import cities, norm
from .provider import destination, Gap, Retry


def corroborate(job,cfg,provider,profile,rows,errors):
    domain=profile["id"]
    company=domain.split(".")[0].replace("-"," ")
    city=cities(cfg.city)[1] if cfg.city in ("Nuremberg","Munich","Cologne") else cfg.city
    topic=("Mitarbeiter am Standort Beschäftigte Hauptsitz Kantine Betriebsrestaurant Mittagessen"
           if cfg.locale!="en" else "employees at the site lunch staff canteen headquarters")
    known={r["url"] for r in rows if r["source"]=="extract"}
    try:
        extra=provider.request(job,"search",{"query":f'"{company}" "{city}" {topic}'})
        urls=[]
        for r in extra:
            text=r["title"]+" "+r["text"]
            if (r["url"] not in known and norm(company) in norm(text) and
                any(norm(x) in norm(text) for x in cities(cfg.city)) and
                re.search(r"(?i)mitarbeit|beschäftigt|employees|kantine|restaurant|lunch|mittagessen",text)):
                urls.append(r["url"])
        if urls:
            time.sleep(cfg.domain_delay)
            pages=provider.request(job,"extract",{"urls":list(dict.fromkeys(urls))[:4]})
            rows.extend(p for p in pages if destination(p["url"]))
    except Retry:
        raise
    except Gap as exc:
        errors.append(str(exc))


def schedule(run):
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    with store.tx(ws,worker=True) as db:
        state=db.execute("select state from runs where id=%s and workspace=%s for update",(run,ws)).fetchone()
        if not state or state["state"] not in ("review","partial","completed"):
            raise ValueError("Run must have reached a checkpoint")
        targets=db.execute("""select distinct on(identity) identity,document from snapshots where run=%s
                              order by identity,edition desc""",(run,)).fetchall()
        count=0
        for row in targets:
            fields={c["field"] for c in row["document"]["claims"] if c["status"]=="supported"}
            if ("address" not in fields or {"lunch","local"}<=fields or row["document"].get("verified_pass")):
                continue
            db.execute("update jobs set state='queued',message='Verify',attempts=0 where run=%s and unit=%s",
                       (run,row["identity"]))
            count+=1
        if count:
            db.execute("update runs set state='queued' where id=%s",(run,))
        print("Sites for gap verification",count)


if __name__=="__main__":
    import sys
    from uuid import UUID
    schedule(UUID(sys.argv[1]))
