"""Public-evidence projection. No network, model, persistence or qualification effects."""
from datetime import date
from ..campaign import ALIASES

VERSION="P1"
WEIGHTS=dict(workforce=25,workplace=15,lunch=20,support=10,timing=10,buyer=10,geography=10)
STAGES=("discovered","verified_local","candidate","potential","complete","export_ready","qualified")
GAPS={"No internal canteen":15,"Partial coverage":12,"Dissatisfaction":20,"Replacement sought":20}
UNKNOWN="Unknown"


def area(cfg, municipality, distance=None):
    city=(municipality or "").strip().casefold()
    core=city in {x.casefold() for x in (cfg.city,*ALIASES.get(cfg.city,()))}
    approved=city in {x.casefold() for x in cfg.municipalities}
    nearby=type(distance) in (float,int) and 0<=distance<=cfg.radius
    included=bool(city and (core or cfg.scope=="municipalities" and approved or
                            cfg.scope=="radius" and nearby))
    return dict(municipality=municipality or UNKNOWN,core=core,included=included,
                scope=cfg.scope,distance_km=distance,service="Unconfirmed")


def operations_for(folder,workspace,run):
    """Operator-only local input, never a campaign form field or a research claim."""
    import json
    from uuid import UUID
    path=folder/"operations"/str(UUID(str(workspace)))/(str(UUID(str(run)))+".json")
    if not path.is_file() or path.stat().st_size>64000:
        return {}
    try:
        data=json.loads(path.read_text(encoding="utf-8"))
    except (ValueError,OSError):
        return {}
    if not isinstance(data,dict):
        return {}
    return {k:v for k,v in data.items() if isinstance(v,dict) and
            all(isinstance(v.get(field),str) for field in ("ref","url","confirmed","address","weekday"))}


def coverage(p,proof,asof):
    """Only trusted, run-scoped operations evidence supplied outside the public config."""
    if not proof or not p["site"] or proof.get("address")!=p["address"]["value"]:
        return None
    try:
        days=(asof-date.fromisoformat(proof["confirmed"])).days
    except (KeyError,ValueError,TypeError):
        return None
    from .provider import destination
    if (0<=days<=90 and proof.get("ref") and destination(proof.get("url",""))
            and proof.get("weekday") and any(c.get("weekday")==proof["weekday"]
                                            for c in p["groups"].get("presence",[]))):
        return proof


def evidence(*claims):
    refs={}
    for c in claims:
        if c and c.get("ref") and c.get("url"):
            refs[c["ref"]]={k:c.get(k) for k in ("ref","url","published","retrieved","event","posting_date")}
    return list(refs.values())


def evaluate(f,weights):
    """Score only normalized facts. One highest level per factor, never sum repeated mentions."""
    parts={}
    used=set()
    def award(k,n,why,missing,*claims):
        refs=[r for r in evidence(*claims) if r["ref"] not in used]
        if not refs:
            n=0
        cap=weights[k]
        points=(n*cap+WEIGHTS[k]//2)//WEIGHTS[k]
        if points:
            used.update(r["ref"] for r in refs)
        parts[k]=dict(points=points,cap=cap,references=refs if points else [],
                      reason=(why if points else "")+(" · " if points and points<cap else "")+
                             (missing if points<cap or not points else ""))
    count=f.get("count")
    basis=f.get("basis",UNKNOWN)
    historical=basis=="Historical site observation"
    scale=bool(f.get("allocated") and count and count>=f["minimum"] and not f.get("conflict")
               and f.get("staff") and evidence(f["staff"]))
    band=25 if scale and 100<=count<=500 and f.get("central_band",True) else 20
    award("workforce",(12 if historical else band) if scale else 0,basis,
          "Refresh dated staffing" if historical else "Check a current site-specific 100–500 range",f.get("staff"))
    local=bool(f.get("local") and f.get("resolved") and evidence(f.get("address")))
    industry=f.get("industry")
    activity=f.get("activity") if local else None
    sector=3 if f.get("sector_clue") else 5
    award("workplace",(sector if industry else 0)+(10 if activity else 5 if local else 0),
          "Workplace activity" if activity else "Sector indicator" if f.get("sector_clue") else "Sector or location evidence",
          "Verify business activity and concentrated on-site work",industry,activity,None if activity else f.get("address"))
    meal=f.get("meal") if local else None
    gap=GAPS.get((meal or {}).get("value"),0)
    award("lunch",gap,"Documented provision issue","Check uncovered days and current satisfaction",meal)
    subsidy=f.get("subsidy") if local else None
    benefit=f.get("benefit")
    award("support",10 if subsidy else 5 if f.get("funded") else 3 if benefit else 0,
          "Meal subsidy" if subsidy else "Employer-level benefit only","Verify local food support",subsidy or benefit)
    triggers=f.get("events",{}) if local else {}
    # A provision claim used above cannot earn the same observation again as timing.
    triggers={k:v for k,v in triggers.items() if v["ref"] not in used}
    kinds=set(triggers)
    timing=10 if len({c["ref"] for c in triggers.values()})>=2 else 6 if kinds else 0
    award("timing",timing,", ".join(sorted(kinds)),"Verify two distinct recent events",*triggers.values())
    buyer=f.get("buyer") or {}
    level=10 if buyer.get("confirmed") and local else 8 if buyer.get("scope")=="local" and local else 5 if buyer else 2
    award("buyer",level,buyer.get("classification","Relevant department only"),
          "Confirm named local purchasing remit",buyer or f.get("department"))
    peer=f.get("peer") if local else None
    award("geography",10 if f.get("same_address") else 5,"Shared address" if f.get("same_address") else "Shared postal area",
          "Verify a second employer at this address",peer)
    if parts["geography"]["points"]:
        parts["geography"]["references"]+=evidence(f["address"])
    risk=f.get("risk") or ("Incumbent service • verify gaps before spend" if f.get("incumbent") else
        "Refresh historical staffing" if historical else "No defensible site scale" if not scale else
        "Lunch provision unresolved" if not gap else "Demand and authority require validation")
    held=bool(f.get("blocked") or f.get("incumbent") and not gap)
    candidate=bool(not f.get("excluded") and (local or scale or f.get("city_clue") or
                   f.get("sector_clue") and industry or f.get("resolved") and industry))
    provisional=bool(local and f.get("directory_priority") and evidence(f.get("directory_ref")))
    potential=bool(candidate and local and (scale or provisional) and industry and not held)
    complete=bool(f.get("complete") and local)
    stages=dict(discovered=True,verified_local=local,candidate=candidate,potential=potential,
                complete=complete,export_ready=bool(complete and f.get("ready")),qualified=False)
    score=sum(c["points"] for c in parts.values())
    best=max(parts,key=lambda k:parts[k]["points"])
    check=("Which operating address and legal operator are current?" if not local else
           "How many employees are based at this workplace today?" if not scale or historical else
           "Which weekdays, if any, lack suitable catering?" if not gap else "Who owns the local catering decision?")
    questions=dict(attendance="How many people overlap on site on each weekday?",
                   participation="How many order lunch on those days?",
                   provision="Does existing provision miss any days or teams?" if f.get("incumbent") else
                             "What lunch provision exists and where are the gaps?",
                   contract="What contract, renewal date and satisfaction issues apply?",
                   budget="What employer contribution is available?",
                   responsibility="Who approves this site's food budget?",
                   interest="Is there genuine interest in a discussion?",
                   tasting="Would a tasting be appropriate, and when?")
    return dict(version=VERSION,score=score,components=parts,stages=stages,basis=basis,
                confidence=f.get("confidence","Limited"),service=f.get("service","Unconfirmed"),
                priority=bool(candidate and not held and (scale or provisional or f.get("city_clue") or local and buyer)),
                strongest=best+" · "+parts[best]["reason"].split(" · ")[0] if score else "Insufficient evidence",
                risk=risk,question=check,questions=questions,hold=held,incumbent=bool(f.get("incumbent")),
                area=f.get("area"),missing=[k for k,c in parts.items() if not c["references"]])


def facts(p,cfg):
    g=p["groups"]
    def first(k):
        return next(iter(g.get(k,[])),None)
    staff=p["staff"]
    source=staff["source"] or {}
    count=staff["estimate"] or staff["minimum"]
    lo,hi=source.get("lower"),source.get("upper")
    basis={"A":"Current site fact","B":"Approximate site estimate","C":"Historical site observation",
           "D":"Supported site interval","E":"Company-wide workforce"}.get(staff["level"],UNKNOWN)
    if staff["conflict"]:
        basis="Conflicting information"
    elif basis==UNKNOWN:
        if p["capacity"]:
            basis="Local FTE" if p["capacity"].get("unit")=="FTE" else "Site capacity"
        elif any(c["type"]=="city" for c in p["indicators"]):
            basis="City-level workforce"
    meals={c["value"]:c for c in p["meals"]}
    meal=max((c for val,c in meals.items() if val in GAPS),key=lambda c:GAPS[c["value"]],default=None)
    location=area(cfg,p["address"].get("city"),p["address"].get("distance_km"))
    local=p["site"] and location["included"]
    blocked=p["tier"]=="Excluded" or p["lunch"]=="Conflict"
    return dict(resolved=p["resolved"],local=local,area=location,address=p["address"],
        basis=basis,count=count,minimum=cfg.minimum,conflict=staff["conflict"],staff=source,
        allocated=bool(p["resolved"] and source.get("scope")=="site" and source.get("status")=="supported"
                       and source.get("unit") not in ("FTE","capacity") and not (lo and lo<cfg.minimum)
                       and (local or staff["level"]=="C" and source.get("site_evidence"))),
        central_band=not (lo and hi) or 100<=lo<=hi<=500,industry=first("industry") if p["industry"] else None,
        activity=first("presence"),benefit=first("funding") or first("benefits"),
        funded=bool(first("funding")),subsidy=meals.get("Meal subsidy"),buyer=p["buyer"],department=first("department"),
        meal=meal,incumbent="Internal canteen" in p["lunch"] or "External provider" in meals or bool(first("group_catering")),
        excluded=blocked,blocked=blocked,events=p["signals"],confidence=p["confidence"],
        complete=p["complete"],ready=p["statuses"]["export_ready"])
