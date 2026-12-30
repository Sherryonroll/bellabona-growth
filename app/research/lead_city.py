"""Live strategy adapter for the existing resolver, evidence planner and scorer."""
from collections import Counter
import re
from uuid import UUID

from . import lead_facts as facts, lead_pages as pages, lead_planning as planning, lead_rank, store
from .provider import destination, Gap
from .subjects import key
from .sources import root
from .evidence import HOSTILE


def city_queries(cfg):
    local=facts.cities(cfg.city)
    place=local[min(1,len(local)-1)]
    direct=[
        '"Standort" "Mitarbeiter" "GmbH" Kontakt Technologie Anschrift',
        '"GmbH" "Standort" Maschinenbau Fertigung Mitarbeiter Kontakt Anfahrt',
        '"unser Büro" Team Software GmbH Karriere Kontakt Adresse',
        '"Hauptsitz" Mitarbeiter Unternehmensberatung IT Unternehmen Kontakt',
        '"Niederlassung" Logistik Mitarbeiter Jobs GmbH Standort Kontakt',
        '"Standort" Ingenieurbüro Mitarbeitende Anfahrt GmbH',
        '"unsere Zentrale" Arbeitgeber Versicherung Bank Mitarbeitende Karriere',
        '"GmbH" "Essenszuschuss" Büro Mitarbeiter Benefits Karriere',
        '"Standort" "Mitarbeitende" Medizintechnik Verwaltung Gesundheitswesen Anschrift',
        '"neues Büro" Standort eröffnet Mitarbeiter Unternehmen Umzug',
        '"HR Manager" "Office Manager" Karriere Standort Unternehmen Benefits',
        '"Mitarbeiter am Standort" Geschäftsbericht Beschäftigte Unternehmen',
        '"Betriebsrestaurant" Karriere Arbeitgeber Mitarbeiter Benefits',
        'office location employees engineering company contact careers',
        '"Arbeitsplätze" Gewerbepark Industriepark Mieter Firmen',
        '"Unternehmenssitz" Dienstleister Mitarbeiter Anfahrt Standorte',
        '"Standort" "Kontakt" IT-Dienstleister Softwareentwicklung GmbH Team',
        '"Anfahrt" "Standort" Industrie Elektronik Mitarbeiter GmbH',
        '"Standort" öffnet neues Werk Neubau Beschäftigte Presse',
        '"Benefits" "Mittagessen" Mitarbeiter Karriere Büro',
    ]
    tags=["staff","production","workplace","regional","production","staff","regional","subsidy","hr",
          "opening","hr","reports","lunch","workplace","industrial","staff","workplace","production","expansion","benefits"]
    if cfg.program=="B":
        for tag,q in planning.territories(cfg,30,Counter()):
            yield tag,q
        for word in ("IT-Dienstleister","Industrieautomation","Wirtschaftsprüfung","Medizintechnik",
                     "Logistikzentrum","Architekturbüro","Industrieservice","Finanzdienstleister","Pharma",
                     "Maschinenbau","Steuerberatung","Gesundheitsverwaltung","Elektrotechnik","Digitalagentur",
                     "Versicherung","Druckerei","Software","Kontraktlogistik","Produktion","Beratung"):
            yield "regional",f'"{place}" "{word}" GmbH Belegschaft Arbeitgeber Standort Anfahrt'
    else:
        for i,(tag,term) in enumerate(zip(tags,direct)):
            town=cfg.city if i==13 else place
            yield tag,f'"{town}" {term}'
        yield from planning.territories(cfg,15,Counter())


def identity(p):
    return key(p["name"]),p["domain"].removeprefix("www.")


def prior_profiles(ws):
    """History only supplies comparison keys after city discovery, or reviewed profiles in expansion."""
    from tools.replay_leads import archive
    from .lead_account import archive as location
    from .lead_pilot import workspace
    if ws!=workspace():
        raise Gap("Archived data belongs to another workspace.")
    _,old,_=archive(location())
    return old


def saved(ws,run):
    with store.tx(ws,worker=True) as db:
        data=db.execute("""select c.profile,s.document->'pages' additions,s.document->'research'->'replay' replay
            from companies c join lateral (select document from snapshots where run=c.run and identity=c.identity
            order by edition desc limit 1) s on true where c.run=%s and c.workspace=%s order by c.identity""",
            (run,ws)).fetchall()
    for item in data:
        p=item["profile"]
        p.pop("reserved",None)
        p.update(seeds=p["seeds"]+(item["additions"] or []),previous_replay=item["replay"] or {},reused_from=str(run))
        yield p


def local_order(profile,cfg):
    return lead_rank.project(profile,facts.analyze(profile,cfg),cfg)


def collect(job,cfg,provider):
    from .strategy import resolve
    seen={}
    visited=set()
    stats=[]
    budget={"A":22,"B":43,"E":15}[cfg.program]
    spent=0
    dry=0
    for topic,query in city_queries(cfg):
        if spent>=budget or dry>=5:
            break
        deep=topic in ("reports","expansion") and spent+2<=budget and (cfg.program=="B" or dry>0)
        values=provider.request(job,"search",{"query":query,"depth":"advanced" if deep else "basic"})
        before=len(visited)
        for v in values:
            if destination(v["url"]) and not HOSTILE.search(v["title"]+" "+v["text"]):
                seen.setdefault((v["url"],v["source"],pages.fingerprint(v)),v)
                visited.add(root(v["url"]))
        spent+=2 if deep else 1
        stats.append(dict(topic=topic,query=query,depth="advanced" if deep else "basic",
                          added=len(visited)-before,hits=len(values),reported=job["request_stats"]["reported"]))
        dry=0 if len(visited)>before else dry+1
    # Short passages for entity detection. Full accepted text only enters a matching publisher's file.
    samples=[dict(r,text=r["text"][:1700]) for r in seen.values()]
    profiles,audit=resolve(samples,cfg.model_copy(update={"target":180}),None,None,0)
    from .discovery import candidates,DENY,brand
    known={p["id"] for p in profiles}
    for p in candidates(samples,cfg):
        if p["id"] not in known and p["legal"] and not p["ambiguous"] and brand(p["name"])==brand(p["id"].split(".")[0]):
            profiles.append(p)
            known.add(p["id"])
    found=[]
    for p in profiles:
        host=p["id"]
        if not destination("https://"+host+"/") or set(host.split("."))&DENY or p.get("ambiguous"):
            continue
        if re.search(r"(?i)\b(?:jobs|branchenbuch|firmenverzeichnis|agenturen in|ranking|anbieter in|stellenangebote|kontakt zu)\b|\s\d+\. ",p["name"]):
            continue
        direct=[r for r in seen.values() if facts.related(destination(r["url"]),host)]
        if not direct or not any(facts.location(t["title"]+" "+t["text"],cfg) for t in direct):
            continue
        if any(re.search(r"(?i)personaldienstleister|zeitarbeit|recruitment agency|stellenportal|jobbörse|branchenbuch",
                  r["title"]+" "+r["text"][:240]) for r in direct):
            continue
        p.update(domain=host,origin="Tavily · "+cfg.program,seeds=direct)
        found.append(p)
    job["screening"]=dict(queries=stats,examined=len(seen),candidates=len(found),discovery_units=spent,
                           reviewed_pages=len(audit),outcomes=dict(Counter(a.get("outcome") for a in audit)))
    return found,spent


def merge(pool):
    """Do not combine evidence for different entities sharing a domain."""
    hosts={}
    names=set()
    for p in pool:
        name,host=identity(p)
        if host in hosts:
            prior=hosts[host]
            if key(prior["name"])==name:
                prior["seeds"].extend(p["seeds"])
            continue
        if name and name not in names:
            names.add(name)
            hosts[host]=p
    return list(hosts.values())


def stage(job,cfg,provider):
    ws=job["workspace"]
    phase=cfg.program
    if phase in ("C","D"):
        candidates=list(saved(ws,UUID(cfg.plan.source)))
        ranked=[]
        for p in candidates:
            row=local_order(p,cfg)
            if row["local"] and row["stage"] not in ("Resolve conflict","Outside size"):
                # Enrich and carry forward every selected workplace, including already resolved evidence.
                risk=row["stage"]=="Coverage review"
                ranked.append(((risk,not row["icp"],not row["eligible"],not row["potential"],-row["score"],
                               -row["coverage"],row["company"].casefold()),p))
        pool=[p for _,p in sorted(ranked,key=lambda a:a[0])][:cfg.pool_limit]
        for n,p in enumerate(pool):
            planning.profile_score(p,cfg)
            p["ordinal"]=n
        planning.distribute(pool,cfg.limit,cfg.plan.depth)
        for p in pool:
            p["ceiling"]=min(p["ceiling"],cfg.priority_ceiling)
        job["screening"]=dict(queries=[],examined=len(candidates),candidates=len(pool),discovery_units=0)
        return pool,""
    found,cost=collect(job,cfg,provider)
    # No earlier employers enter the search queries. Compare only after the new search stream resolves.
    if phase=="E":
        with store.tx(ws,worker=True) as db:
            prior=db.execute("""select profile->>'name' name,profile->>'domain' domain from companies c
                  join city_orders o on o.id=c.run where o.phase<>'E' and c.workspace=%s""",(ws,)).fetchall()
        names={key(p["name"]) for p in prior}
        domains={p["domain"] for p in prior}
        found=[p for p in found if key(p["name"]) not in names and p["domain"] not in domains]
    else:
        old=prior_profiles(ws)
        names={key(p["name"]) for p in old}
        domains={p.get("domain") for p in old}
        for p in found:
            p["known_before"]=key(p["name"]) in names or p["domain"] in domains
        if phase=="B":
            with store.tx(ws,worker=True) as db:
                previous=db.execute("select id from city_orders where phase='A'").fetchone()["id"]
            carried=list(saved(ws,previous))
            for p in old:
                if p.get("legacy_rank") and p.get("domain") and destination("https://"+p["domain"]+"/")==p["domain"]:
                    p.update(known_before=True,origin="Retained reviewed evidence")
                    carried.append(p)
            found=carried+found
    pool=merge(found)
    for p in pool:
        planning.profile_score(p,cfg)
    pool=[p for p in pool if "discovery" in p]
    pool.sort(key=lambda p:(not bool(p.get("legacy_rank") or p.get("reused_from")),
        "address" not in p["discovery"]["confirmed"],bool(p.get("known_before")),not bool(p.get("legal")),
        -p["discovery"]["score"],p["id"]))
    job["screening"]["combined"]=len(pool)
    pool=pool[:cfg.pool_limit]
    for i,p in enumerate(pool):
        p["ordinal"]=i
        p["ceiling"]=0
    # Give more capacity to not-yet-supported sites with a credible first-party lead.
    remaining=cfg.limit-cost
    for n in range(3):
        for p in sorted(pool,key=lambda p:(bool(p.get("known_before")),not bool(p.get("legal")),
                       "address" in p["discovery"]["confirmed"],-p["discovery"]["score"])):
            if remaining and not (p.get("legacy_rank") or p.get("reused_from")):
                p["ceiling"]+=1
                remaining-=1
    return pool,"" if pool else "No resolved employers. Review the retained discovery pages."


def yield_check(ws,run,spent):
    """Check exact measured increments, including responses in the current unfinished job."""
    import json
    from .lead_permit import Config
    folder=store.PRIVATE/"measurements"/str(run)
    folder.mkdir(parents=True,exist_ok=True)
    for n in range(25,spent+1,25):
        path=folder/(str(n)+".json")
        if not path.exists():
            with store.tx(ws,worker=True) as db:
                cfg=Config.model_validate(db.execute("select config from runs where id=%s",(run,)).fetchone()["config"])
                profiles={r["identity"]:r["profile"] for r in db.execute(
                    "select identity,profile from companies where run=%s",(run,))}
                results=db.execute("""select c.unit,u.response,u.measured from city_requests c join usage u
                    on u.id=c.ticket where c.run=%s and u.status='ok' order by c.ticket""",(run,)).fetchall()
            baseline={k:set(local_order(p,cfg)["missing"]) for k,p in profiles.items()}
            total=0
            for hit in results:
                total+=hit["measured"]
                profiles[hit["unit"]]["seeds"].extend(hit["response"])
                if total>=n:
                    break
            gain=sum(len(baseline[k]-set(local_order(p,cfg)["missing"])) for k,p in profiles.items())
            previous=json.loads((folder/(str(n-25)+".json")).read_bytes()) if n>25 else {"gain":0,"flat":0}
            item=dict(through=total,gain=gain,flat=previous["flat"]+1 if gain<=previous["gain"] else 0)
            with path.open("x",encoding="utf-8") as f:
                json.dump(item,f)
        if json.loads(path.read_bytes())["flat"]>=2:
            return False
    return True
