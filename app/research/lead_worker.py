"""Separate operator worker. No provider is instantiated for retained or fixture jobs."""
import argparse
import json
from hashlib import sha256
import re
import sys
import time
from threading import Event, Thread
from uuid import UUID

from . import lead_facts as facts, lead_permit, lead_rank, store
from .provider import Gap, Retry, Tavily, destination
from .subjects import key
from .worker import beat, lock

SECTORS={
    "Technology":("Technologie Softwareunternehmen IT","technology software employers"),
    "Services":("Unternehmensberatung Kanzlei Dienstleistungen","professional services consulting offices"),
    "Manufacturing":("Industrie Produktion Werk","manufacturing industrial plants"),
    "Finance":("Bank Versicherung Finanzdienstleister","financial services insurance employers"),
    "Healthcare":("Klinik Verwaltung Gesundheitswesen","healthcare administration offices"),
    "Logistics":("Logistik Verteilzentrum","logistics distribution center"),
}
CHANNELS=[
    ("Arbeitgeber IHK Firmenverzeichnis Gewerbepark","regional employer list chamber of commerce business park"),
    ("Mitarbeitende am Standort Umwelterklärung","local employees at our site annual report"),
    ("neues Büro eröffnet Standort erweitert","new office opened expansion relocation"),
    ("Karriere Personalreferent Office Manager Stellenangebote","careers HR office manager hiring"),
    ("Büro Standort Kontakt Niederlassung","office corporate locations branch contact"),
    ("Kantine Mittagessen Mitarbeiterrestaurant","workplace lunch staff restaurant"),
]
TARGET={
    "website":("Impressum Standort","company headquarters contact"),
    "address":("Büro Anfahrt Standort Werk","branch site address office"),
    "workforce":("Mitarbeitende am Standort Geschäftsbericht","employees at this site annual report"),
    "industry":("Über uns Branche","our business sector"),
    "canteen":("Kantine Betriebsrestaurant Mitarbeiterrestaurant Essenszuschuss Verpflegung Mittagessen Mitarbeiterverpflegung",
               "canteen cafeteria lunch benefit staff restaurant meal subsidy"),
    "buyer":("Team Personal Standortleitung Geschäftsführung","people office facilities operations finance director"),
    "attendance":("Präsenztage regelmäßig vor Ort Büro Arbeitsmodell","office days regularly on site working pattern"),
    "timing":("neues Büro Umzug Karrierestellen","office opening relocation HR hiring"),
}


def terms(cfg):
    """Interleave local and English terminology without interpolating untrusted page text."""
    areas=facts.aliases(cfg)
    primary=areas[1] if len(facts.cities(cfg.city))>1 else cfg.city
    languages=[0,1] if cfg.locale=="de+en" else [int(cfg.locale=="en")]
    sectors=list(SECTORS.values()) if cfg.sector=="All" else [SECTORS[cfg.sector]]
    # Protect the enrichment budget instead of using a small grant on broad searches.
    count=cfg.discovery_requests
    if cfg.provider=="tavily":
        count=min(count,max(1,cfg.limit//4))
    for n in range(count):
        lang=languages[n%len(languages)]
        towns=([cfg.city if lang else primary]+(cfg.municipalities if cfg.scope=="municipalities" else []))
        city=towns[(n//len(languages))%len(towns)]
        sector=sectors[n%len(sectors)][lang]
        channel=CHANNELS[(n+n//len(CHANNELS))%len(CHANNELS)][lang]
        phrasing=cfg.persona if "Karriere" in channel or "careers" in channel else ""
        yield f'"{city}" {sector} {channel} {phrasing}'.strip()


class Recorded:
    """Simulated basic search and extract. Never offered to production workers."""
    def __init__(self,records):
        self.records=records
        self.calls=[]

    def request(self,job,endpoint,payload):
        self.calls.append(endpoint)
        if endpoint=="extract":
            return [r for r in self.records if r["url"] in payload["urls"]]
        scoped=re.search(r"site:([\w.-]+)",payload["query"])
        return [dict(r,source="search",text=r["text"][:145]) for r in self.records
                if not scoped or facts.related(destination(r["url"]),scoped[1])][:10]


def bundle(cfg,workspace):
    return store.PRIVATE/"inputs"/str(UUID(str(workspace)))/(cfg.grant_id+".json")


def focus_bytes(cfg,workspace,records):
    """Optional admin-bound continuation. Existing evidence stays on this machine."""
    scope={k:getattr(cfg,k) for k in ("city","persona","provider","grant_id","minimum","maximum",
            "scope","sector","exclude_agencies","target","pool_limit","priority_ceiling")}
    return json.dumps(dict(workspace=str(UUID(str(workspace))),scope=scope,records=records),
                      ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()


def focus_pool(cfg,workspace,raw,digest):
    if sha256(raw).hexdigest()!=digest or cfg.scope!="core" or cfg.sector!="All" or cfg.exclude_agencies:
        raise Gap("Continuation was not approved for these parameters.")
    records=json.loads(raw)["records"]
    if (focus_bytes(cfg,workspace,records)!=raw or len(records)>cfg.pool_limit or
            len({p["domain"] for p in records})!=len(records) or
            any(not p.get("hold") or not p.get("legacy_rank") or
                destination("https://"+p["domain"]+"/")!=p["domain"] for p in records)):
        raise Gap("Invalid continuation. No request sent.")
    return [dict(p,ceiling=cfg.priority_ceiling) for p in records]


def gate(job,operation):
    with store.tx(job["workspace"],worker=True) as db:
        store.guard(db,job)
        return lead_permit.check(db,job,operation)


def discover(job,cfg,provider,*,reviewed_terms=None):
    from .strategy import resolve
    seen={}
    error=""
    for query in (terms(cfg) if reviewed_terms is None else reviewed_terms):
        try:
            hits=provider.request(job,"search",{"query":query})
        except Retry:
            raise
        except Gap as exc:
            error=str(exc)
            break
        for row in hits:
            if destination(row["url"]):
                seen.setdefault((row["url"],row["text"]),row)
        if len({destination(k[0]) for k in seen})>=cfg.pool_limit*2:
            break
    settings=cfg.model_copy(update={"target":cfg.pool_limit})
    try:
        profiles,audit=resolve(list(seen.values()),settings,job,provider if not error else None,cfg.resolution_requests)
    except Retry:
        raise
    except Gap as exc:
        error=str(exc)
        profiles,audit=resolve(list(seen.values()),settings,job,None,0)
    job["screening"]=audit
    unique={}
    for p in profiles:
        if cfg.exclude_agencies and any(re.search(r"(?i)personaldienstleister|zeitarbeit|staffing agency|recruitment agency",
                                                  r["title"]+" "+r["text"]) for r in p["seeds"]):
            continue
        p.update(domain=p["id"],origin="Synthetic fixture" if cfg.provider=="fixture" else "Tavily",
                 ceiling=min(cfg.priority_ceiling,max(cfg.standard_ceiling,p.get("ceiling",2))))
        unique.setdefault(key(p["name"]),p)
    return list(unique.values()),error


def targeted(cfg,profile,field,lang):
    towns=facts.cities(cfg.city)
    region=cfg.city if lang else towns[min(1,len(towns)-1)]
    extra=" "+cfg.persona if field=="buyer" else ""
    if field=="buyer" and cfg.plan and cfg.plan.buyers:
        extra+=" "+" ".join(cfg.plan.buyers[:2])
    if field=="workforce" and lang:
        extra=" Beschäftigte am Standort"
    if field=="canteen" and lang:
        extra=" Standort Benefits"
    if getattr(cfg,"program",None) and field in ("address","website"):
        extra=" Kontakt Adresse GmbH Anfahrt" if not lang else " Workplace directions contact"
    return f'site:{profile["domain"]} "{region}" {TARGET[field][lang]}{extra}'


def enrich(profile,cfg,job,provider):
    """Use the field plan for evidence orders and for tightly scoped continuation jobs."""
    if cfg.plan or job.get("controlled"):
        from .lead_planning import follow
        return follow(profile,cfg,job,provider)
    initial=len(profile["seeds"])
    profile=dict(profile,seeds=list(profile["seeds"]))
    attempted=[]
    searched=set()
    used={r["url"] for r in profile["seeds"] if r["source"]=="extract"}
    regional={r["url"] for r in profile.get("origins",[]) if facts.regional(r,profile,cfg)}
    failures=[]
    capacity=min(profile.get("ceiling",0),cfg.priority_ceiling)
    job["ceiling"]=capacity
    requests=0
    def take(endpoint,payload):
        nonlocal capacity,requests
        if cfg.provider=="tavily" and requests:
            time.sleep(cfg.domain_delay)
        requests+=1
        response=provider.request(job,endpoint,payload)
        capacity-=1
        return [r for r in response if facts.related(destination(r["url"]),profile["domain"])
                or endpoint=="extract" and r["url"] in regional and r["url"] in payload["urls"]]
    doc=facts.analyze(profile,cfg)
    while provider is not None and capacity>0:
        lead=lead_rank.project(profile,doc,cfg)
        if lead["stage"] in ("Resolve conflict","Outside size"):
            break
        missing=lead["missing"]+([] if lead["current"] else ["timing"])
        # First pass across the missing factual fields, then a different language before optional timing.
        languages=[0,1] if cfg.locale=="de+en" else [int(cfg.locale=="en")]
        gaps=lead["missing"]
        choices=[(k,lang) for lang in languages for k in gaps]
        if not lead["current"] and (not lead["missing"] or not profile.get("legacy_rank")):
            choices.extend(("timing",lang) for lang in languages)
        pending=next((pair for pair in choices if pair not in searched),None)
        if not pending:
            break
        links=[r["url"] for r in profile["seeds"] if r["source"]=="search" and r["url"] not in used
               and facts.related(destination(r["url"]),profile["domain"])]
        # Reuse known pages, preferring those matching several of the remaining gaps.
        def relevance(url):
            text=" ".join(x["title"]+" "+x["text"] for x in profile["seeds"] if x["url"]==url)
            return sum(any(t.casefold() in text.casefold() for t in (a+" "+b).split() if len(t)>4)
                       for k,(a,b) in TARGET.items() if k in missing)
        links=sorted(set(links),key=lambda u:(-relevance(u),u)) if not attempted else []
        if not attempted and "workforce" in missing and regional-used:
            links=links[:4]+sorted(regional-used)[:1]
        if profile.get("legacy_rank") and not attempted:
            links=[u for u in links if u in regional or relevance(u)]
        try:
            if not links:
                if capacity<2:
                    break
                field,lang=pending
                searched.add(pending)
                attempted.append(field+(" · EN" if lang else " · DE"))
                query=targeted(cfg,profile,field,lang)
                hits=take("search",{"query":query})
                profile["seeds"].extend(hits)
                links=[h["url"] for h in hits if h["url"] not in used]
            urls=list(dict.fromkeys(links))[:5]
            if not urls:
                continue
            if not attempted:
                attempted.append("known pages")
            used.update(urls)
            profile["seeds"].extend(take("extract",{"urls":urls}))
            doc=facts.analyze(profile,cfg)
        except Retry:
            raise
        except Gap as exc:
            failures.append(str(exc))
            break
    return dict(doc,attempted=attempted,errors=failures,pages=profile["seeds"][initial:])


def reuse_pool(job,cfg,grant):
    from .lead_planning import distribute, opportunities, profile_score
    if not (cfg.plan and cfg.plan.source) and not any(op.startswith("reuse=") for op in grant["operations"]):
        return None
    with store.tx(job["workspace"],worker=True) as db:
        parent=lead_permit.reuse_source(db,grant,cfg)
        saved=db.execute("""select c.profile,s.document->'pages' additions,
                   s.document->'research'->'replay' replay from companies c
            join lateral (select document from snapshots where run=c.run and identity=c.identity
                          order by edition desc limit 1) s on true
            where c.run=%s and c.workspace=%s order by c.identity""",(parent,job["workspace"])).fetchall()
    # Re-evaluate the original captures, never copy a prior score or approval.
    candidates=[]
    for item in saved:
        p=item["profile"]
        p.pop("reserved",None)
        if cfg.plan:
            p["previous_replay"]=item["replay"] or {}
        p.update(reused_from=str(parent),seeds=p["seeds"]+(item["additions"] or []))
        row=lead_rank.project(p,facts.analyze(p,cfg),cfg)
        if not (opportunities(row) if cfg.plan else row["missing"]) or row["stage"] in ("Resolve conflict","Outside size"):
            continue
        p["ceiling"]=cfg.priority_ceiling if row["local"] else cfg.standard_ceiling
        priority=(not row["local"],len(row["missing"]),-row["score"],p["id"])
        if cfg.plan:
            priority=(not row["local"],not row["potential"],-row["score"],len(row["missing"]),p["id"])
        candidates.append((priority,p))
    chosen=[p for _,p in sorted(candidates)]
    if cfg.plan:
        chosen=[p for p in chosen if profile_score(p,cfg) is not None][:cfg.pool_limit]
        distribute(chosen,cfg.plan.allowance,cfg.plan.depth)
        job["screening"]=dict(queries=[],examined=len(saved),candidates=len(chosen),discovery_units=0)
    return chosen[:cfg.pool_limit]


def process(job,live=None):
    cfg=lead_permit.Config.model_validate(job["config"])
    if job["attempts"]>3:
        raise Gap("Recovery limit reached.")
    job["operator_run"]=True
    grant=gate(job,"search" if cfg.provider=="tavily" else "replay")
    provider=None
    if cfg.provider=="tavily":
        if not live or live.pilot_run!=job["run"] or not live.metered:
            raise Gap("Bound metered worker required.")
        provider=live
        job["controlled"]=bool(getattr(live,"controlled",None))
    elif cfg.plan:
        from . import lead_simulation
        provider=lead_simulation.provider(cfg,job["workspace"],grant)
    elif cfg.provider=="fixture" or job["unit"]=="discover":
        source=json.loads(bundle(cfg,job["workspace"]).read_bytes())
        if (source["city"],source["provider"],source["grant"])!=(cfg.city,cfg.provider,cfg.grant_id):
            raise Gap("Input belongs to another order.")
        if cfg.provider=="fixture":
            provider=Recorded(source["records"])
    if job["unit"]=="discover":
        focus=[op[6:] for op in grant["operations"] if op.startswith("focus=")]
        reuse=None if cfg.program else reuse_pool(job,cfg,grant)
        if cfg.program:
            if cfg.regional:
                from .regional import stage
            else:
                from .lead_city import stage
            profiles,error=stage(job,cfg,provider)
        elif focus:
            if len(focus)!=1 or reuse is not None or cfg.provider!="tavily":
                raise Gap("Invalid continuation scope.")
            raw=bundle(cfg,job["workspace"]).read_bytes()
            profiles,error=focus_pool(cfg,job["workspace"],raw,focus[0]),""
        elif reuse is not None:
            profiles,error=reuse,""
        elif cfg.plan:
            profiles,error=lead_simulation.discover(job,cfg,provider)
        elif cfg.provider=="retained":
            profiles,error=source["records"][:cfg.pool_limit],""
        else:
            profiles,error=discover(job,cfg,provider)
        store.finish(job,"partial" if error or len(profiles)<cfg.target else "completed",
                     error or ("Pool below target" if len(profiles)<cfg.target else ""),profiles=profiles)
    else:
        with store.tx(job["workspace"],worker=True) as db:
            profile=db.execute("select profile from companies where run=%s and identity=%s",
                               (job["run"],job["unit"])).fetchone()["profile"]
        if cfg.regional:
            from .regional import investigate
            doc=investigate(profile,cfg,job,provider)
        else:
            doc=enrich(profile,cfg,job,provider)
        row=lead_rank.project(profile,doc,cfg)
        store.finish(job,"partial" if doc["errors"] else "completed" if row["complete"] else "review",
                     " ".join(doc["errors"]),document=doc)


def step(only=None,live=None):
    from .lead_pilot import selected
    if ((not live and store.DB!="bb_s82_stage") or
            (live and (not only or live.pilot_run!=only or
             store.DB!="bb_s3" and not (selected()==only==getattr(live,"controlled",None))))):
        raise Gap("Use the designated worker and matching grant.")
    job=store.claim(only=only,engine=True,live=bool(live))
    if not job:
        return False
    stop=Event()
    Thread(target=beat,args=(job,stop),daemon=True).start()
    try:
        try:
            process(job,live)
        except Retry as exc:
            store.finish(job,"queued" if job["attempts"]<3 else "partial",str(exc),delay=max(exc.wait,2**job["attempts"]))
        except Gap as exc:
            store.finish(job,"partial",str(exc))
        except (ValueError,TypeError,KeyError,OSError,IndexError):
            store.finish(job,"failed","Invalid evidence or missing input. Check this order.")
    except store.Stale:
        pass
    finally:
        stop.set()
    return True


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--live-order",type=UUID)
    parser.add_argument("--drain",action="store_true")
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    provider=None
    if args.live_order:
        if store.DB=="bb_s82_stage":
            if __import__("os").environ.get("BB_CITY_PROGRAM")=="8.2D" and not args.check:
                from .area_control import run
                return run(args.live_order)
            if __import__("os").environ.get("BB_CITY_PROGRAM")=="8.2C" and not args.check:
                from .lead_program import run as city_run
                return city_run(args.live_order)
            from .lead_retry import run
            return run(args.live_order,args.check)
        if store.DB!="bb_s3" or args.check:
            raise SystemExit("Live worker disabled in staging.")
        secret=sys.stdin.buffer.read(513).decode("ascii").strip()
        if not secret.startswith("tvly-") or len(secret)>512:
            raise SystemExit("Local worker launcher required.")
        provider=Tavily(secret,metered=True)
        provider.pilot_run=args.live_order
    elif store.DB!="bb_s82_stage":
        raise SystemExit("No offline staging database selected.")
    with lock("research-worker" if provider else "recovery-stage-worker") as owner:
        if not owner:
            raise SystemExit("Worker already running.")
        try:
            while True:
                if not step(args.live_order,provider):
                    if args.drain:
                        break
                    time.sleep(1)
        finally:
            if provider:
                provider.client.close()


if __name__=="__main__":
    main()
