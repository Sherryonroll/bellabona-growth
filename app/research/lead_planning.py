"""City research territories, scoped candidate selection and deterministic follow-up planning."""
from collections import Counter
import re

from . import lead_facts as facts, lead_pages as pages, lead_rank
from .provider import destination

TERRITORIES=(
    ("benefits","Arbeitgeber Mittagessen Mitarbeiterbenefits","employer lunch benefits"),
    ("staff","Mitarbeitende am Standort Beschäftigte","employees at the site headcount"),
    ("expansion","Standorterweiterung neue Arbeitsplätze","workplace expansion new jobs"),
    ("subsidy","Essenszuschuss Mitarbeiterverpflegung Karriere","meal subsidy lunch voucher careers"),
    ("regional","IHK Arbeitgeberprofil regionale Unternehmen","regional employers chamber company profile"),
    ("workplace","Office Manager Büroleitung Stellenangebote","workplace manager hiring office"),
    ("relocation","Firmenumzug neuer Firmensitz","headquarters relocation new office"),
    ("industrial","Gewerbepark Industriepark Arbeitgeber","business park tenants employers"),
    ("hr","Personalreferent HR Manager gesucht","people and culture recruitment"),
    ("production","Industrieproduktion Logistik Arbeitsstätte","manufacturing logistics distribution workplaces"),
    ("facilities","Facility Manager Gebäudemanagement Stellenangebote","facilities operations job vacancy"),
    ("opening","Niederlassung neues Büro eröffnet","office opening local branch"),
    ("reports","Geschäftsbericht Umwelterklärung Belegschaft","annual report site workforce"),
    ("lunch","Betriebsrestaurant Kantine Standort Beschäftigte","staff restaurant canteen workplace"),
    ("new-benefits","neue Benefits Essensangebot Beschäftigte","new employee benefits onsite lunch"),
)
SECTOR_RX={"Technology":"software|technolog|informatik|IT-Dienst","Services":"beratung|consulting|services",
           "Healthcare":"healthcare|krankenhaus|klinik","Finance":"finance|bank|finanz|insurance",
           "Logistics":"logistik|logistics|distribution","Manufacturing":"manufactur|maschinenbau|fertigung"}
CORE=("buyer","workforce","canteen","address","website","industry")


def territories(cfg,count,feedback):
    from .lead_worker import SECTORS
    locs=facts.aliases(cfg)
    primary=locs[min(1,len(facts.cities(cfg.city))-1)]
    towns=[None]+(cfg.municipalities if cfg.scope=="municipalities" else [])
    languages=[0,1] if cfg.locale=="de+en" else [int(cfg.locale=="en")]
    sectors=(cfg.plan.sectors if cfg.plan else []) or ([cfg.sector] if cfg.sector!="All" else list(SECTORS))
    personas=[cfg.persona]+(cfg.plan.buyers if cfg.plan else [])
    todo=list(TERRITORIES)
    seen=set()
    for i in range(count):
        topic=i%len(todo)
        cycle=i//len(todo)
        town=towns[(topic+cycle//len(languages))%len(towns)]
        lang=languages[(i//len(towns))%len(languages)]
        title,de,en=todo[topic]
        if cycle and not feedback.get(title) and cycle>=2:
            continue
        if title=="lunch" and feedback.get("incumbent",0)>max(1,cfg.pool_limit//5):
            continue
        area=town or (facts.cities(cfg.city)[0] if lang else primary)
        sector=SECTORS[sectors[(i+cycle)%len(sectors)]][lang] if cfg.plan and cfg.plan.sectors or cycle else ""
        buyer=personas[(topic+cycle)%len(personas)] if title in ("hr","workplace","facilities") else ""
        query=" ".join(f'"{area}" {en if lang else de} {sector} {buyer}'.split())
        if query not in seen:
            seen.add(query)
            yield title,query


def profile_score(p,cfg):
    raw=p["seeds"]+p.get("origins",[])
    usable=[r for r in raw if not pages.NOISE.search(r["title"]+" "+r["url"])]
    text=" ".join(r["title"]+" "+r["text"] for r in usable)
    sectors=cfg.plan.sectors if cfg.plan else []
    if sectors and not any(re.search(SECTOR_RX[k],text,re.I) for k in sectors):
        return None
    ranked=sorted(((pages.assess(r,CORE+("timing",),cfg.city),r) for r in usable),
                  key=lambda pair:-pair[0][0])
    if not ranked:
        return None
    (value,fields,why),best=ranked[0]
    incumbent=bool(re.search(r"(?i)unsere kantine|betreiben.{0,30}kantine|our staff restaurant",text))
    # Search hints never count as a verified workplace. Prioritize captures with a verifiable site.
    result=lead_rank.project(p,facts.analyze(p,cfg),cfg)
    confirmed=[k for k in facts.REQUIRED if k not in result["missing"]]
    if any(v["source"]=="extract" for v in usable):
        value+=len(confirmed)*3+15*result["local"]+8*result["potential"]+6*bool(result["current"])
        if result["stage"] in ("Resolve conflict","Outside size"):
            value-=25
    p["discovery"]=dict(source=best["url"],reason=why,fields=fields,confirmed=confirmed,
        relevance="Review uncovered shifts" if incumbent else "Assess weekday meal demand and local workforce",
        score=value+int(bool(p.get("legal")))*4,incumbent=incumbent)
    if cfg.plan and cfg.plan.mode=="enrich":
        p["discovery"]["directions"]=len(opportunities(result))
    return p["discovery"]["score"]


def shortlist(profiles,cfg):
    """Reward multiple potential fields, and interleave incumbent and non-incumbent leads."""
    selected=[]
    for p in profiles:
        if profile_score(p,cfg) is not None:
            selected.append(p)
    selected.sort(key=lambda p:(-p["discovery"]["score"],p["id"]))
    normal=[p for p in selected if not p["discovery"]["incumbent"]]
    served=[p for p in selected if p["discovery"]["incumbent"]]
    result=[]
    while normal or served:
        result.extend(normal[:4])
        del normal[:4]
        if served:
            result.append(served.pop(0))
    return result[:cfg.pool_limit]


def distribute(pool,available,depth):
    """Partition a run once, before concurrent workers claim children. Unused portions never roll over."""
    if not pool:
        return
    for p in pool:
        p["ceiling"]=0
    for _ in range(2):
        for p in pool:
            if available:
                p["ceiling"]+=1
                available-=1
    # Protect one pass over known gaps and a multi-page extraction before extra depth.
    for n in range(3,9):
        for p in pool:
            if available and p.get("discovery",{}).get("directions",0)+1>=n:
                p["ceiling"]+=1
                available-=1
    if depth=="selective" and len(pool)>10:
        deeper=min(available//2,120)
        for i in range(deeper):
            if pool[i%10]["ceiling"]<14:
                pool[i%10]["ceiling"]+=1
                available-=1
    while available:
        start=available
        for n,p in enumerate(pool):
            ceiling=14 if depth=="selective" and n<10 else 8
            units=min(available,ceiling-p["ceiling"],2 if n<10 else 1)
            p["ceiling"]+=units
            available-=units
        if available==start:
            break


def opportunities(row):
    fields=[k for k in CORE if k in row["missing"]]
    if not row["current"]:
        fields.append("timing")
    if row["potential"] and "research" in row:
        if row["buyer"] and not row["matched"]:
            fields.append("buyer")
        if row["fields"]["attendance"]["status"] not in facts.VALID:
            fields.append("attendance")
    return fields


def batches(choices,limit=5):
    """Prefer a useful first page for each unresolved field, then fill by marginal evidence."""
    reserved=set()
    chosen=[]
    for row in choices:
        if row["score"] and len(chosen)<limit and set(row["fields"])-reserved:
            chosen.append(row)
            reserved.update(row["fields"])
    for row in choices:
        if len(chosen)>=limit:
            break
        if row["score"] and row not in chosen:
            chosen.append(row)
    for row in choices:
        if row in chosen:
            row["selected"]=True
        elif row["score"]:
            row["reason"]="Deferred by batch or allowance"
    return chosen


def follow(profile,cfg,job,provider):
    """Read retained passages first. One opportunity per gap precedes a second language pass."""
    from .lead_worker import targeted
    from .provider import Gap, Retry
    import time
    seeds=list(profile["seeds"])
    start=len(seeds)
    subject=dict(profile,seeds=seeds)
    doc=facts.analyze(subject,cfg)
    row=lead_rank.project(subject,doc,cfg)
    initial=opportunities(row)
    gaps=set(row["missing"])
    limit=profile.get("ceiling",0)
    live=cfg.provider=="tavily"
    if live:
        limit=min(cfg.priority_ceiling,limit)
    job["ceiling"]=limit
    program=getattr(cfg,"program",None)
    allowed=cfg.plan is not None and cfg.plan.depth=="selective" and (not live or program in ("C","D"))
    ordered=initial.copy()
    if program:
        early=("address","website","workforce","industry","timing","buyer","canteen","attendance")
        if row["local"]:
            early=("buyer","workforce","timing","canteen","industry","attendance")
            if profile.get("ordinal",0)%3==1:
                early=("timing","workforce","buyer","canteen","industry","attendance")
            if profile.get("ordinal",0)%3==2:
                early=("workforce","canteen","buyer","timing","industry","attendance")
        ordered=[k for k in early if k in initial]
    elif live and job.get("controlled"):
        ordered=[k for k in ordered if k in ("buyer","workforce","canteen","timing")]
    schedule=ordered.copy()
    attempted=[]
    diagnostics=[]
    exhausted=set()
    corpus=getattr(provider,"evidence_key",None) if not live else None
    if program:
        corpus="programme-8.2C-"+cfg.city
    prior=profile.get("previous_replay") or {}
    if not corpus or corpus!=prior.get("corpus"):
        prior={}
    used=set(prior.get("fetched",[]))
    past=set(prior.get("queries",[]))
    closed=set(prior.get("exhausted",[]))
    skipped=set(schedule).intersection(closed)
    schedule=[f for f in schedule if f not in closed]
    choices=[]
    traffic=[]
    failures=[]
    remaining=limit
    selected_directions=set()
    langs=[0,1] if cfg.locale=="de+en" else [int(cfg.locale=="en")]
    def eligible():
        return [r for r in seeds if facts.related(destination(r["url"]),profile["domain"])]
    def send(kind,payload,depth,field):
        nonlocal remaining
        charge=2 if depth=="advanced" else 1
        if charge>remaining:
            raise Gap("No remaining planned allowance.")
        if live and traffic:
            time.sleep(cfg.domain_delay)
        before=len(seeds)
        if not live or program:
            payload=dict(payload,depth=depth)
        hits=provider.request(job,kind,payload)
        remaining-=charge
        for item in hits:
            if facts.related(destination(item["url"]),profile["domain"]) and (
                    kind!="extract" or item["url"] in payload["urls"]):
                seeds.append(item)
        if kind=="extract":
            diagnostics.extend(job.pop("url_diagnostics",[]) or pages.diagnostics(payload["urls"],
                dict(results=[dict(url=h["url"],raw_content=h["text"]) for h in hits])))
        traffic.append(dict(kind=kind,field=field,depth=depth,allocation=charge,received=len(seeds)-before,
                            reported=job.get("request_stats",{}).get("reported") if live else 0))
        return len(seeds)-before

    while provider and remaining>0 and row["stage"] not in ("Outside size","Resolve conflict"):
        missing=opportunities(row)
        if not missing:
            break
        candidates=pages.rank(eligible(),missing,cfg.city,used)
        candidates=[r for r in candidates if r["url"] not in used]
        viable=[r for r in candidates if r["score"]]
        schedule=[f for f in schedule if f in missing]
        # Hold enough capacity for each other initial direction, including timing.
        spare=remaining-len(schedule)
        first=not traffic
        try:
            verify_first=first and bool(gaps & {"website","address"}) and not profile.get("legacy_rank")
            if program:
                verify_first=verify_first and not any(s["source"]=="extract" for s in seeds)
                if schedule and not verify_first and not spare>1:
                    viable=[]
            if viable and (verify_first or not schedule or remaining==1 or (first and spare>1 and viable[0]["score"]>=6)
                           or spare>1 and len(viable)>=5):
                group=batches(candidates)
                choices.extend(candidates)
                links=[x["url"] for x in group]
                use_deep=allowed and spare>=2 and any(
                    ("workforce" in x["fields"] and ".pdf" in x["url"].lower()) or
                    x["cache"] in ("Partial prior capture","Different edition","Different reporting period") for x in group)
                depth="advanced" if use_deep else "basic"
                used.update(links)
                attempted.append("Selected pages · "+depth)
                send("extract",dict(urls=links),depth,"evidence")
            else:
                if remaining==1 and not viable and not schedule:
                    break
                if schedule:
                    field=schedule.pop(0)
                    lang=langs[0]
                else:
                    field=next((k for k in missing if k not in exhausted and k in selected_directions),None)
                    if not field or len(langs)<2 or remaining<2:
                        break
                    exhausted.add(field)
                    lang=langs[-1]
                extra=allowed and field in ("buyer","workforce","timing") and remaining>=len(schedule)+3 and (
                    profile.get("ceiling",0)>=7 and not any(field in v["fields"] for v in viable))
                depth="advanced" if extra else "basic"
                query=targeted(cfg,profile,field,lang)
                if query in past:
                    if lang==langs[0] and len(langs)>1 and targeted(cfg,profile,field,langs[-1]) not in past:
                        lang=langs[-1]
                        exhausted.add(field)
                        query=targeted(cfg,profile,field,lang)
                    else:
                        skipped.add(field)
                        continue
                past.add(query)
                attempted.append(field+(" · EN" if lang else " · DE"))
                selected_directions.add(field)
                existing={(r["url"],pages.fingerprint(r)) for r in seeds}
                n=send("search",dict(query=query),depth,field)
                if not n or all((r["url"],pages.fingerprint(r)) in existing for r in seeds[-n:]):
                    exhausted.add(field)
                    closed.add(field)
            if traffic[-1]["received"]:
                doc=facts.analyze(subject,cfg)
                row=lead_rank.project(subject,doc,cfg)
        except Retry:
            raise
        except Gap as exc:
            if attempted and attempted[-1].startswith("Selected pages"):
                diagnostics.extend(job.pop("url_diagnostics",[]) or
                                   [dict(url=u,reason="Unknown") for u in links])
            failures.append(str(exc))
            break
    choices.extend(pages.rank(eligible(),opportunities(row),cfg.city,used))
    unique={}
    for choice in choices:
        if choice["url"] not in unique or choice["selected"]:
            unique[choice["url"]]=choice
    reason={}
    for k in opportunities(row):
        reason[k]=("Conflicting evidence" if k in row["fields"] and row["fields"][k]["status"]=="Conflicting"
                   else "Exhausted on unchanged evidence" if k in skipped else
                   "Preferred buyer function unconfirmed" if k=="buyer" and row["buyer"] else
                   "No supported current source" if k in selected_directions else
                   "Planned allowance exhausted" if not remaining else "Review scope or size")
    return dict(doc,attempted=attempted,errors=failures,pages=seeds[start:],
        research=dict(replay=dict(corpus=corpus,queries=sorted(past),fetched=sorted(used),
                                  exhausted=sorted(closed)) if corpus else {},
            initial=initial,recovered=sorted(gaps-set(row["missing"])),remaining=reason,
            investigated=sorted(selected_directions),reserved=limit-remaining,allowance=limit,simulated=not live,
            next_cost=(len(set(reason)-skipped)+int(bool(set(reason)-skipped))),traffic=traffic,decisions=list(unique.values()),
            diagnostics=diagnostics,by_reason=dict(Counter(v["reason"] for v in diagnostics))))
