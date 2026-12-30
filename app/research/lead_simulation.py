"""Offline adapters. Generated pages are self-contained fixtures. Archived rows never leave this host."""
from collections import Counter
from datetime import date,timedelta
from hashlib import sha256
import json
import re

from . import lead_facts as facts, lead_pages, lead_planning as planning
from .provider import destination, Gap
from .evidence import HOSTILE


def fictional(cfg,day):
    """A synthetic search corpus, independent of the requested ranking and minimum size."""
    cities=[cfg.city]+(list(cfg.municipalities) if cfg.scope=="municipalities" else [])
    kinds=["Softwareentwicklung","Maschinenbau","Logistikdienstleister","Unternehmensberatung",
           "Finanzdienstleister","Krankenhausverwaltung"]
    first=["Wolken","Fabel","Beispiel","Muster","Probe","Stern","Test","Demo","Kiesel","Zauber",
           "Sonnen","Feder","Fantasie","Papier","Flieder","Wiesen","Winter","Sommer"]
    second=["werk","stern","garten","hafen","licht","wolke","welle","sonne","brise","quelle"]
    stamp=day.isoformat()
    recent=(day-timedelta(days=14)).isoformat()
    for i in range(len(first)*len(second)):
        city=cities[i%len(cities)]
        nick=first[i%len(first)]+second[i//len(first)]
        name=nick+" GmbH"
        host=nick.lower()+".de"
        staff=[135,85,290,40,520,180,90,220,170,380,112,20,76][i%13]
        lunch=["haben wir keine Kantine","bieten wir Essenszuschuss","betreiben wir eine Kantine",
               "treffen wir uns gelegentlich zum gemeinsamen Mittagessen","haben wir keine Kantine",
               "gibt es eine Teeküche","haben wir keine Kantine"][i%7]
        role=["Office Manager: Mila Musterfrau","HR Manager: Clara Testmann","Facility Manager: Lino Beispiel",
              "Büroleitung: Ria Fiktiva","Head of Finance: Jona Muster","Personalabteilung"][i%6]
        event=[f"{name} eröffnete am {recent} ein neues Büro in {city}.",
               f"{name} sucht ab sofort einen HR Manager in {city} seit {recent}. Jetzt bewerben!",
               "Jobs und Karriere.","Unser Unternehmen wurde 1950 gegründet."][i%4]
        intro=f"{name} · Büro {city} · Teststraße {i+1}, 12345 {city} · Branche: {kinds[i%6]}. "
        text=f"Am Standort {city} arbeiten {staff} Mitarbeitende. Am Standort {city} {lunch}. "
        details=f"Am Standort {city} arbeiten wir regelmäßig vor Ort. {role}. {event}"
        for path,title,body in [("standort","Standort",intro+text),
                                ("karriere","Karriere Benefits",intro+text+details),
                                ("team","Team",intro+details),("datenschutz","Datenschutz",intro+"Daten aus anderen Quellen bezogen werden.")]:
            yield dict(url="https://"+host+"/"+path,title=f"{name} {title} {city}",source="extract",
                       retrieved=stamp,published=None,text=body)


class Replay:
    def __init__(self,records,cfg):
        self.cfg=cfg
        self.records=records
        # A pass may omit repeated reads only within the same scoped, immutable offline corpus.
        scope=(cfg.city,cfg.scope,cfg.municipalities,cfg.radius,cfg.locale,cfg.persona,cfg.plan.buyers,
               cfg.plan.sectors,cfg.plan.depth,records)
        self.evidence_key=sha256(json.dumps(scope,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        self.calls=[]
        self.spent=0
        self.seen=set()
        self.by_url={}
        self.captures={}
        for p in records:
            if p.get("source")=="extract" and destination(p["url"]):
                self.by_url.setdefault(p["url"],[]).append(p)
                self.captures.setdefault(destination(p["url"]),[]).append(p)

    def request(self,job,endpoint,payload):
        price=2 if payload.get("depth")=="advanced" else 1
        if self.spent+price>self.cfg.plan.allowance:
            raise Gap("Simulation allowance reached.")
        self.spent+=price
        self.calls.append(endpoint)
        if endpoint=="extract":
            selected=[]
            for u in payload["urls"]:
                versions=self.by_url.get(u,[])
                if versions:
                    ordered=sorted(versions,key=lambda r:(r.get("retrieved") or "",len(r["text"])),reverse=True)
                    chosen={}
                    for row in ordered:
                        identity=(lead_pages.edition(row),row.get("period"),row.get("published"),lead_pages.fingerprint(row))
                        chosen.setdefault(identity,row)
                        if price==1 or len(chosen)>=3:
                            break
                    selected.extend(chosen.values())
            return selected
        query=payload["query"]
        domain=re.search(r"site:([\w.-]+)",query)
        tokens=set(re.findall(r"[\w]{4,}",query.casefold()))
        locations={v.casefold() for v in facts.aliases(self.cfg)}
        topics=tokens-locations
        scored=[]
        for r in self.records:
            host=destination(r["url"])
            if not host or domain and not facts.related(host,domain[1]):
                continue
            text=(r["title"]+" "+r["text"]).casefold()
            if not domain and not facts.location(text,self.cfg):
                continue
            if HOSTILE.search(text):
                continue
            # Reuse actual saved search excerpts for retained history. No synthesized report content.
            if self.cfg.provider=="retained" and r["source"]!="search":
                continue
            score=sum(w in text for w in tokens)+int(not lead_pages.NOISE.search(r["title"]+" "+r["url"]))
            if not score:
                continue
            if self.cfg.plan.sectors and not any(re.search(planning.SECTOR_RX[s],text,re.I) for s in self.cfg.plan.sectors):
                continue
            if domain and not any(w in text for w in tokens if w not in domain[1] and not facts.location(w,self.cfg)):
                continue
            if not domain:
                explicit=bool(re.search(r"\b(?:gmbh|ag|kg|se|ltd|ug)\b",text))
                evidence=sum(bool(re.search(pattern,text,re.I)) for pattern in lead_pages.FIELDS.values())
                address=bool(re.search(r"\b\d{5}\s+\w+",text))
                if lead_pages.NOISE.search(r["title"]+" "+r["url"]) and not re.search("impressum|imprint",r["url"],re.I):
                    continue
                score+=int(explicit)*4+int(address)*3+min(4,evidence)
                score+=min(6,2*sum(w in text for w in topics))
                if self.cfg.provider=="retained" and host in self.captures:
                    score+=2
            if price==2:
                # Deep replay ranks by matches within a single passage, not invented extra results.
                score+=max((sum(w in line for w in topics) for line in text.split("•")),default=0)
            scored.append((host in self.seen,-score,host,r["url"],r))
        hits={}
        for _,_,host,url,row in sorted(scored,key=lambda r:r[:-1]):
            identity=(url,lead_pages.fingerprint(row)) if domain and price==2 else url if domain else host
            if identity in hits:
                continue
            hits[identity]=dict(row,source="search",text=row["text"][:850],partial=True)
            self.seen.add(host)
            if len(hits)>=10:
                break
        return list(hits.values())


def provider(cfg,workspace,grant):
    from .lead_worker import bundle
    if not cfg.plan or cfg.provider=="tavily" or "evidence-v2" not in grant["operations"]:
        raise Gap("Offline evidence order required.")
    day=grant["expires"].date()-timedelta(days=1)
    if cfg.provider=="fixture":
        records=list(fictional(cfg,day))
    else:
        raw=bundle(cfg,workspace).read_bytes()
        if "archive="+sha256(raw).hexdigest() not in grant["operations"]:
            raise Gap("Recorded source changed. Check the original captures.")
        records=json.loads(raw)
    return Replay(records,cfg)


def discover(job,cfg,provider):
    from .strategy import resolve
    seen={}
    feedback=Counter()
    log=[]
    allowance=cfg.plan.allowance
    # Cover all territories before expansion. Leave most capacity for evidence retrieval.
    count=min(60,max(1,allowance//4))
    if cfg.pool_limit>=80:
        count=min(60,max(count,min(allowance//3,30)))
    stale=0
    for topic,query in planning.territories(cfg,count,feedback):
        if provider.spent>=count:
            break
        advanced=(cfg.plan.depth=="selective" and topic in ("reports","regional","expansion")
                  and provider.spent+2<=count and (stale or cfg.pool_limit>=50))
        depth="advanced" if advanced else "basic"
        rows=provider.request(job,"search",dict(query=query,depth=depth))
        before=len(seen)
        for p in rows:
            if not destination(p["url"]):
                continue
            seen.setdefault((p["url"],lead_pages.fingerprint(p)),p)
        added=len(seen)-before
        feedback[topic]+=added
        feedback["incumbent"]+=sum(bool(re.search("(?i)unsere kantine|betreiben.{0,30}kantine",p["text"])) for p in rows)
        log.append(dict(topic=topic,query=query,depth=depth,added=added))
        stale=0 if added else stale+1
        minimum=min(count,15 if cfg.provider=="retained" or cfg.pool_limit>=50 else 4)
        if (len({destination(u) for u,h in seen})>=max(12,cfg.pool_limit*2) and len(log)>=minimum) or stale>=4:
            break
    settings=cfg.model_copy(update={"target":min(180,max(30,cfg.pool_limit*2))})
    if cfg.provider=="retained":
        # Re-evaluate only captures for publishers independently surfaced by the city queries.
        discovered={destination(u) for u,h in seen}
        for host,group in provider.captures.items():
            if host in discovered:
                for r in group:
                    if not HOSTILE.search(r["text"]):
                        seen.setdefault((r["url"],lead_pages.fingerprint(r)),r)
    # Keep resolutions bounded. The full saved passages are reattached by host below.
    sources=[dict(p,text=p["text"][:2300]) if len(p["text"])>2300 else p for p in seen.values()]
    profiles,audit=resolve(sources,settings,job,None,0)
    unique={}
    from .subjects import key
    for p in profiles:
        if cfg.exclude_agencies and any(re.search(r"(?i)personaldienstleister|zeitarbeit|staffing agency|recruitment agency",
                r["title"]+" "+r["text"]) for r in p["seeds"]):
            continue
        if cfg.provider=="retained":
            p["seeds"]=[r for r in p["seeds"] if r["source"]!="extract"]
            known={(r["url"],lead_pages.fingerprint(r)) for r in p["seeds"]}
            p["seeds"].extend(r for r in provider.captures.get(p["id"],[]) if (
                r["url"],lead_pages.fingerprint(r)) not in known and not HOSTILE.search(r["text"]))
        p.update(domain=p["id"],origin="Synthetic fixture" if cfg.provider=="fixture" else "Recorded search replay")
        unique.setdefault(key(p["name"]),p)
    pool=planning.shortlist(list(unique.values()),cfg)
    planning.distribute(pool,allowance-provider.spent,cfg.plan.depth)
    job["screening"]=dict(queries=log,examined=len(seen),candidates=len(unique),discovery_units=provider.spent,
                          rejected=len(audit)-sum(a.get("outcome")=="Retained" for a in audit))
    return pool,""
