"""Replay a completed local operator run into an isolated child. Offline by default."""
import argparse
import re
import time
from uuid import UUID, uuid5

from . import store
from .provider import destination, Gap, Retry
from .strategy import field_query, priorities, screen
from .discovery import geography, cities, norm


def prepare(ws,parent):
    from .screening import prequalify
    request=uuid5(parent,"evidence-recovery-v3")
    with store.tx(ws,worker=True) as db:
        source=db.execute("""select * from runs where id=%s and workspace=%s
            and state in ('review','completed','partial') for update""",(parent,ws)).fetchone()
        if not source or source["config"].get("preview"):
            raise ValueError("A finished operator run is required")
        existing=db.execute("select id from runs where workspace=%s and request=%s",(ws,request)).fetchone()
        if existing:
            return existing["id"]
        cfg=store.Settings.model_validate(source["config"])
        records=db.execute("""select c.profile,j.state from companies c join jobs j on
             c.run=j.run and j.unit=c.identity where c.run=%s order by j.id""",(parent,)).fetchall()
        audit=[]
        for row in records:
            p=row["profile"]
            origins=p.get("origins",[])
            p.update(prequalify(p,p["seeds"]+origins,cfg))
            _,decisions=screen(p["seeds"]+origins,cfg)
            for item in decisions:
                item.update(outcome="Rejected" if row["state"]=="cancelled" else "Retained",domain=p["id"],priority=p["priority"])
                audit.append(item)
        child=db.execute("""insert into runs(workspace,request,campaign,revision,config,screening)
             values(%s,%s,%s,%s,%s,%s) returning id""",(ws,request,source["campaign"],source["revision"],
             store.Jsonb(source["config"]),store.Jsonb(audit))).fetchone()["id"]
        for record in records:
            if record["state"]=="cancelled":
                continue
            profile=dict(record["profile"],parent=str(parent),reserved=0)
            db.execute("insert into companies values(%s,%s,%s,%s)",(ws,child,profile["id"],store.Jsonb(profile)))
            db.execute("insert into jobs(workspace,run,unit) values(%s,%s,%s)",(ws,child,profile["id"]))
        return child


def retained(job,profile):
    with store.tx(job["workspace"],worker=True) as db:
        data=db.execute("""select u.response from usage u join runs r on r.id=u.run where
          r.workspace=%s and r.config=%s and r.id in (%s,%s) and u.status='ok' order by u.id""",
          (job["workspace"],store.Jsonb(job["config"]),UUID(profile["parent"]),job["run"])).fetchall()
    origins=profile.get("origins",[])
    urls={r["url"] for r in origins}
    titles={r["url"]:r["title"] for r in profile["seeds"]+origins}
    rows=[r for t in data for r in t["response"] if ".".join(destination(r["url"]).split(".")[-2:])==profile["id"]
          or (job["config"].get("commercial") and r["source"]=="extract" and r["url"] in urls)]
    if job["config"].get("commercial"):
        rows=[dict(r,title=titles.get(r["url"],r["title"])) if r["source"]=="extract" else r for r in rows]
    return origins+rows


PATTERNS={
    "local":r"\d+[\d.,]* (?:mitarbeit|beschäftigt|menschen|kolleg|employees|people)",
    "lunch":r"kantine|betriebsrestaurant|mitarbeiterrestaurant|essenszuschuss|essensgutschein|canteen",
    "buyer":r"personalleit|HR director|head of people|standortleit|büroleit|workplace manager|office manager",
    "move":r"umgezogen|neue.{1,14}büro|standort.{0,15}eröffnet|office opening",
    "hiring":r"personalreferent|office manager|hr manager|office management",
    "address":r"impressum|anschrift|straße|strasse|standort"
}


def targets(profile,rows,cfg,missing):
    known={r["url"]:r["text"] for r in rows if r["source"]=="extract"}
    scores={}
    if not missing:
        return []
    for row in rows:
        if row["source"]!="search" or re.search(r"/(?:kunden|referenz|projekte|portfolio|case-stud)",row["url"],re.I):
            continue
        url=row["url"]
        if re.search(r"(?i)\.pdf$|/blog/|/tag/|/loesungen/|/leistungen/|/fachwoerter|/ratgeber|/premium-|/job/|/at/|/es/|/pl/|/fr/|/p/|/c/|/archive/",url):
            continue
        local=geography(row["text"]+" "+row["title"],cfg)=="city"
        local_path=any(norm(place) in norm(url.split("/",3)[-1]) for place in cities(cfg.city))
        branch=re.search(r"/(niederlassungen|branches|locations|standorte)/",url)
        if branch and not local_path:
            continue
        if url not in known and local_path and branch:
            scores[url]=10
        if url not in known and re.search(r"(?i)/(?:team|benefits|unternehmen/profil|offenestellen|stellenangebote|karriere)/?$",url):
            scores[url]=5
        if "address" in missing and url not in known and re.search(r"/(impressum|kontakt)/?$",url):
            scores[url]=7
        if re.search(r"(?i)/jobs/?$|/jobboerse|/berufsfelder/|/professional-fields/|/stellenangebote/leitung-",url):
            continue
        for field in missing:
            pattern=PATTERNS[field]
            if re.search(pattern,row["text"],re.I) and not re.search(pattern,known.get(url,""),re.I):
                if field=="local" and re.search(r"weltweit|worldwide|across|deutschlandweit|global|mehreren standorten",row["text"],re.I):
                    continue
                if not local and field not in ("lunch","buyer"):
                    continue
                if field=="move" and "standort-" in url and not local_path:
                    continue
                points=3*local+2*(field in ("local","lunch"))+int(url not in known)
                scores[url]=max(points,scores.get(url,0))
    from .sources import select
    pool=[r for r in rows if r["source"]=="search" and r["url"] in scores]
    pool.sort(key=lambda r:-scores[r["url"]])
    return select(pool,profile,cfg)[0]


def focus(job,cfg,provider,profile,rows,errors):
    job["parent"]=UUID(profile["parent"])
    missing=priorities(profile,rows,cfg)
    try:
        if profile.get("passages"):
            field,urls=profile["passages"]
            available={r["url"] for r in rows if r["source"]=="search"}
            if field not in missing or not set(urls)<=available:
                raise Gap("Inspect the source match before a focused extraction.")
            time.sleep(cfg.domain_delay)
            rows.extend(provider.request(job,"extract",{"urls":urls,
                "passage":f"{cfg.city} {cities(cfg.city)[-1]} "+field_query(field,profile,cfg).split(" ",1)[1]}))
            return
        for field in profile["focus"]:
            if field not in missing:
                continue
            query=field_query(field,profile,cfg)
            batch=provider.request(job,"search",{"query":query})
            rows.extend(r for r in batch if ".".join(destination(r["url"]).split(".")[-2:])==profile["id"])
        links=targets(profile,rows,cfg,missing)
        if links:
            time.sleep(cfg.domain_delay)
            rows.extend(provider.request(job,"extract",{"urls":links}))
    except Retry:
        raise
    except Gap as exc:
        errors.append(str(exc))


def schedule(ws,child,plan,*,passages=False):
    """One explicit, bounded second pass per company. Never alter parent rows."""
    with store.tx(ws,worker=True) as db:
        run=db.execute("select state,config from runs where workspace=%s and id=%s for update",(ws,child)).fetchone()
        if not run or run["state"] not in ("review","partial","completed"):
            raise ValueError("Wait for cached processing")
        for domain,fields in plan.items():
            if passages:
                field,urls=fields
                if field not in PATTERNS or not 1<=len(urls)<=5 or any(
                        ".".join(destination(url).split(".")[-2:])!=domain for url in urls):
                    raise ValueError("Invalid source plan")
                key="passages"
            else:
                from .planning import TOPICS
                valid=TOPICS if run["config"].get("commercial") else PATTERNS
                if not fields or len(fields)>3 or len(set(fields))!=len(fields) or not set(fields)<=valid.keys():
                    raise ValueError("Invalid field plan")
                key="focus"
            changed=db.execute("""update companies set profile=profile || %s where run=%s and identity=%s
                and profile ? 'parent' and not (profile ? %s)""",(store.Jsonb({key:fields}),child,domain,key))
            if changed.rowcount!=1:
                raise ValueError("Invalid or previously scheduled company")
            db.execute("update jobs set state='queued',attempts=0,due=now() where run=%s and unit=%s",(child,domain))
        if plan:
            db.execute("update runs set state='queued' where id=%s",(child,))


if __name__=="__main__":
    from .worker import step
    parser=argparse.ArgumentParser()
    parser.add_argument("parent",type=UUID)
    args=parser.parse_args()
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    child=prepare(ws,args.parent)
    print("Child",child,flush=True)
    with store.tx(ws) as db:
        if db.execute("select 1 from companies where run=%s and (profile ? 'focus' or profile ? 'passages')",(child,)).fetchone():
            raise SystemExit("Cached replay already completed.")
    while step(None,only=child):
        print(".",end="",flush=True)
