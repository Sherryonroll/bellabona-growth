"""Commercial review projection. No network, free-form overrides or approval authority."""
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import csv
import io
import json
import re

from . import area_market, commercial_reading as cr, lead_facts as facts
from .exports import safe

FIELDS=(*facts.REQUIRED,"meals","attendance")
WEIGHTS={"workforce":25,"workplace":15,"lunch":20,"timing":10,"buyer":10,"geography":10,"evidence":10}
ROLES={"Functional professional","Local management"}
INACTIVE={"Closure","Relocation out","Obsolete address","Wrong employer"}
VERSION="site-review-1"

def known(v):
    return v["status"] in facts.VALID and bool(v["ref"])

def validated(screen,claims,run):
    """Review is a disposition of an exact generated claim. It cannot provide replacement facts."""
    if screen["run"]!=claims["run"] or str(run)!=claims["run"] or screen["observed"]!=claims["observed"]:
        raise ValueError("Stale review")
    day=date.fromisoformat(claims["observed"])
    if day>date.today():raise ValueError("Future review")
    groups=defaultdict(list)
    for marker,decision in screen["decisions"].items():
        v=dict(claims["suggestions"][marker])
        domain=v.pop("identity")
        key=sha256(json.dumps([domain,v],ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:20]
        action=decision["action"]
        if (key!=marker or action not in {"accept","archive","corporate","context","withhold"} or not v["ref"]
                or not v["url"].startswith("https://") or not v["excerpt"]
                or (facts.iso(v["retrieved"]) or date.max)>day):
            raise ValueError("Stale or incomplete claim")
        if action=="withhold":continue
        v.update(note=decision["note"],review=marker,status="Verified")
        if action=="corporate":
            if v["field"]!="buyer":raise ValueError("Invalid classification")
            v.update(kind="Corporate professional",scope="Employer")
        if v["field"]=="event":
            stamp=date.fromisoformat(v["event_date"])
            if stamp>day or v["age_days"]!=(day-stamp).days:raise ValueError("Event date")
            v["historical"]=v["age_days"]>v["window"]
        if v["field"]=="workforce":v["status"]="Supported estimate"
        if action=="archive":
            v["historical"]=True
            if not v.get("published"):v["observation_date"]=None
        if v.get("historical"):v["status"]="Historical"
        if action=="context":v["status"]="Use withheld"
        groups[domain].append(v)
    return groups

def accepted(original,review,claims):
    base={k:facts.fact() for k in FIELDS}
    if review:
        if original["company"]!=review["company"] or not original["local"]:raise ValueError("Review mismatch")
        for k in FIELDS:
            ref=review[k+"_ref"]
            if not ref:continue
            val=original["fields"][k]
            if (not known(val) or val["ref"]!=ref or review[k+"_value"]!=val["value"] or
                    val["url"]!=review[k+"_source"]):raise ValueError("Stale field mask")
            base[k]=dict(val,field=k,origin="Previous review",transport="Retained extract")
        if known(base["buyer"]):
            local=re.search(r"niederlassungsleiter|betriebsleitung|standortleiter",base["buyer"]["role"],re.I)
            base["buyer"]["kind"]=("Local management" if local else "Functional professional") if (
                review["role_class"]=="Functional or local manager") else review["role_class"]
    elif any(c["field"]=="address" and known(c) for c in claims):
        v=original["fields"]["website"]
        if original["local"] or not known(v):raise ValueError("Not an unresolved identity")
        base["website"]=dict(v,field="website",origin="Retained",transport="Retained extract")
    evidence=[v for v in base.values() if known(v)]
    events=[]
    meals=[]
    counts=[]
    destinations=[]
    for v in claims:
        k=v["field"]
        evidence.append(v)
        if not known(v):continue
        if k=="event":
            events.append(v)
            if v["value"]=="Relocation out":
                for m in re.finditer(r"(?:Campus|Standort nach|standort nach|Umzug nach|Produktionsstandort in) ([A-ZÄÖÜ][a-zäöüß-]{2,30})\b",v["excerpt"]):
                    destinations.append(dict(city=m[1],status="Announced receiving location",ref=v["ref"],
                                             employer=original["company"],workforce="Unknown",ranked=False))
        elif k=="workforce":
            if v["scope"] in ("Workplace","Single-site estimate"):counts.append(v)
        elif k=="canteen":
            if v["scope"]=="Workplace":base[k]=v
        elif k=="meals":meals.append(v)
        elif k=="buyer":
            if v["employer"]!=original["company"] or not v.get("person") or not v.get("role"):raise ValueError("Role identity")
            if v["kind"] in ROLES|{"Management referral","Corporate professional"}:base[k]=v
        elif k in ("industry","address","attendance"):base[k]=v
    if counts:
        base["workforce"]=cr.combine(counts+([base["workforce"]] if known(base["workforce"]) else []))
    if meals:
        base["meals"]=dict(meals[0],value=" · ".join(dict.fromkeys(v["value"] for v in meals)),
            scope="Employer" if any(v["scope"]!="Workplace" for v in meals) else "Workplace")
    return base,evidence,events,meals,destinations

def score(f,events,arrangements,geo,minimum):
    """Component ledger. A coverage field never scores an unsupported commercial condition."""
    points={}
    trace=[]
    def add(key,value,why,*sources):
        refs=list(dict.fromkeys(v["ref"] for v in sources if known(v)))
        if not 0<=value<=WEIGHTS[key] or value and not refs:raise ValueError("Score without support")
        points[key]=value
        trace.append(dict(key=key,points=value,reason=why,refs=refs))
    workforce=f["workforce"]
    low=workforce.get("lower") if known(workforce) else None
    enough=bool(low and low>=minimum)
    big=bool(low and low>500)
    w=0 if not enough else 18 if big else 25 if low>=100 else 20
    add("workforce",w,"Complex procurement possible above 500" if big else "Local scale for a trial" if enough else
        "Below the size screen" if low else "Local size unknown",workforce)
    sector=f["industry"]
    desk=known(sector) and bool(re.search(r"software|IT |finance|banking|professional|insurance|advertising|consulting",sector["value"],re.I))
    add("workplace",15 if known(f["attendance"]) else 8 if desk else 5 if known(sector) else 0,
        "Regular attendance evidenced" if known(f["attendance"]) else "Office-oriented sector, attendance unknown" if desk
        else "Operating sector known, schedule unknown" if known(sector) else "Sector not established",sector,f["attendance"])
    incumbent=f["canteen"]["value"]=="Confirmed canteen" or any(v["value"]=="On-site catering" for v in arrangements)
    regular=[v for v in arrangements if v["value"] in ("Shared lunch routine","Recurring meal","Subsidy","External catering")]
    local=any(v["scope"]=="Workplace" for v in regular)
    missing=f["canteen"]["value"]=="Confirmed absence"
    add("lunch",0 if incumbent else 20 if missing and regular else 15 if missing or local else 10 if regular else 0,
        "Incumbent provision. No gap inferred" if incumbent else "Explicit absence of canteen" if missing else
        "Site meal practice" if local else "Employer meal practice. Check site applicability" if regular else "No supported recurring need",
        f["canteen"],*regular)
    upside=[e for e in events if e["direction"]=="positive"]
    recent=any(e["age_days"]<=90 for e in upside)
    add("timing",10 if recent else 5 if upside else 0,"Recent workplace event" if recent else
        "Within event window, older than 90 days" if upside else "No in-window positive event",*upside)
    role=f["buyer"].get("kind","Unknown")
    add("buyer",10 if role in ROLES else 5 if role=="Management referral" else 2 if role=="Corporate professional" else 0,
        role+" · purchasing authority unverified",f["buyer"])
    add("geography",10 if geo=="City" else 7,"City workplace" if geo=="City" else "Approved regional municipality",f["address"])
    support=[f[k] for k in facts.REQUIRED if known(f[k])]
    add("evidence",min(10,len({x["url"] for x in support})*2),
        "Distinct supporting pages, up to five. Same publisher may recur",*support)
    total=sum(points.values())
    caution=[e for e in events if e["direction"]=="negative"]
    if caution:
        points["caution"]=-min(12,total)
        total+=points["caution"]
        trace.append(dict(key="caution",points=points["caution"],reason="Recheck the remaining operation and employer",
                          refs=[v["ref"] for v in caution]))
    if incumbent or any(e["direction"]=="caution" for e in events):
        cap=35
        if total>cap:
            points["incumbent"]=cap-total
            trace.append(dict(key="incumbent",points=cap-total,reason="Existing provision limits priority",
                              refs=[f["canteen"]["ref"]] if incumbent else [e["ref"] for e in events if e["direction"]=="caution"]))
    return points,trace,enough

# Commercial hypotheses and questions, separate from observations.
STRATEGIES={
 "incumbent":("Check service coverage only","The current provider may already cover every workday.",
               "Do opening hours and eligibility already cover every team?","Ask about exceptions before proposing a supplement."),
 "hiring":("Check onboarding and team breaks","Schedules may differ by department.",
           "When someone joins the team, how do they find lunch options for their shift?","Explore an opt-in lunch on an induction day."),
 "opening":("Check the post-move routine","The office may already have a settled arrangement.",
            "Since the opening, how have you organised lunch on shared office days?","Review one high-attendance day at the new office."),
 "shared":("Build around a shared break","An existing routine may meet the need.",
           "How do colleagues organise food on days when they eat together?","Explore pre-ordering without disrupting the shared break."),
 "subsidy":("Check benefit eligibility","A framework agreement may constrain choice.",
            "Which lunch options, if any, can staff use with their existing benefit?","Verify benefit rules and supplier commitments first."),
 "print":("Explore production break windows","A handover at the gate may be impractical.",
          "Where and when could an order reach the printing team without interrupting production?","Check one break and a permitted collection point."),
 "staffing":("Size the permanent office separately","Many employees may work at client sites.",
             "How many of the internal team normally spend lunch here?","Start with the internal office on a shared day."),
 "contact":("Check staggered availability","The team may need continuous desk cover.",
            "Are breaks staggered to maintain service levels?","Test two collection windows for a single team."),
 "outdoor":("Separate office and field days","Field visits may change the headcount.",
            "On which day are most colleagues back in the office for lunch?","Check the office team's most predictable day."),
 "finance":("Understand who owns the benefit","Decisions may sit outside this site.",
            "Is lunch organised locally or through a central benefits team?","Check the route to a local benefits trial."),
 "software":("Size a shared project day","Hybrid attendance may vary.",
             "Which project day has the most predictable lunchtime attendance?","Compare a pre-order cut-off with the team calendar."),
 "site":("Verify an addressable lunch group","There may be no regular shared lunch window.",
         "How many people are usually here during the same lunch break?","Establish attendance and existing provision before a pilot.")
}

def strategy(f,current):
    events={v["value"] for v in current}
    if f["canteen"]["value"]=="Confirmed canteen" or "On-site catering" in f["meals"]["value"]:return "incumbent"
    if "Hiring" in events:return "hiring"
    if events & {"Office opening","Relocation in"}:return "opening"
    if re.search("Shared|Recurring",f["meals"]["value"]):return "shared"
    if "Subsidy" in f["meals"]["value"]:return "subsidy"
    for pattern,key in [("printing","print"),("staffing","staffing"),("contact centre","contact"),("outdoor","outdoor"),
                        ("banking|finance|insurance","finance"),("software|IT |network","software")]:
        if re.search(pattern,f["industry"]["value"],re.I):return key
    return "site"

def build(batch,reviewed,decisions,claims,screen,cfg,earlier):
    day=claims["observed"]
    new=validated(screen,claims,batch["run"]["id"])
    initial={v["id"]:v for v in reviewed}
    review={v["id"]:v for v in decisions}
    raw={v["id"]:v for v in batch["rows"]}
    if (set(review)!={k for k,v in raw.items() if v["local"]} or
        set(initial)!={k for k,v in review.items() if v["workplace_screen"]=="Keep for research"} or
        not set(new)<=raw.keys() or set(new)&(review.keys()-initial.keys())):raise ValueError("Scope changed")
    result=[]
    for key,r in raw.items():
        prev=initial.get(key)
        held=review.get(key) if not prev else None
        f,evidence,events,meals,receivers=accepted(r,prev,new[key])
        sources=[v for v in events if v["direction"]=="negative" and v["value"] in INACTIVE]
        local=bool(prev or known(f["address"])) and not sources and not held
        stage=("Previous exclusion" if held else "Inactive site" if sources else
               "Reviewed" if prev else "Recovered" if local else "Unresolved")
        if held:
            evidence=[dict(r["fields"][k],field=k,origin="Original match",transport="Retained extract",status="Excluded")
                      for k in ("website","address") if r["fields"][k]["ref"]]
        decision=held["review_notes"] if held else "Closure or outward relocation at the original address" if sources else (
            "Operating address recovered" if stage=="Recovered" else "Retained with field decisions" if local else "Workplace not verified")
        geo=r.get("geography","")
        if stage=="Recovered":
            geo="City" if f["address"]["city"]==area_market.core(cfg.city) else "Region"
        if local and not (known(f["address"]) and known(f["website"])):raise ValueError("Missing site")
        current=[e for e in events if e["direction"]=="positive" and local]
        active=[e for e in events if not e["historical"]]
        missing=[k for k in facts.REQUIRED if not known(f[k])]
        covered=len(facts.REQUIRED)-len(missing)
        points,trace,enough=score(f,active,meals,geo,cfg.minimum) if local else ({},[],False)
        total=sum(points.values())
        high=f["workforce"].get("upper")
        outside=known(f["workforce"]) and high is not None and high<cfg.minimum
        potential=bool(local and enough and known(f["industry"]) and (not cfg.maximum or high and high<=cfg.maximum))
        site_need=f["canteen"]["value"]=="Confirmed absence" or (
            known(f["meals"]) and f["meals"]["scope"]=="Workplace" and f["meals"].get("uncovered_need") is True)
        fit=bool(potential and known(f["attendance"]) and site_need and not sources)
        role=f["buyer"].get("kind","Unknown")
        if local and not 0<=total<=100:raise ValueError("Invalid calculation")
        approach=strategy(f,current)
        opportunity,risk,question,angle=STRATEGIES[approach]
        action=("Verify a new operating site separately" if sources else "Resolve the original exclusion with fresh evidence" if held
               else "Recheck the remaining departments and payroll" if any(v["direction"]=="negative" for v in events)
               else "Confirm operating premises" if not local else "Check scale before further review" if outside else
               "Check any uncovered days" if approach=="incumbent" else "Confirm local workforce" if "workforce" in missing else
               "Verify weekday attendance" if not known(f["attendance"]) else "Check existing lunch cover")
        strength="Moderate" if local and covered>=4 else "Limited"
        row=dict(id=key,company=r["company"],commercial=VERSION,rank=None,raw_rank=r["rank"],previous=bool(prev),
            local=local,stage=stage,decision=decision,decision_date=earlier if held else day,as_of=day,geography=geo,
            legacy_rank=r.get("legacy_rank"),fields=f,signals=events,current=current,evidence=evidence,receivers=receivers,
            buyer=local and known(f["buyer"]),buyer_kind=role,authority=False,eligible=False,approved=False,qualified=False,
            potential=potential,icp=fit,complete=local and not missing,coverage=round(100*covered/len(facts.REQUIRED)) if local else 0,
            missing=missing,research_hold=True,priority="Hold" if not local else "Below size" if outside else
            "High" if total>=50 else "Medium" if total>=35 else "Explore",confidence=strength,
            points=points,trace=trace,score=total,rank_reason=" · ".join(f"{p['key']} {p['points']:+}" for p in trace if p["points"]) or decision,
            opportunity=opportunity if local else "No active opportunity",risk=risk if local else decision,action=action,
            question=question if local else "Hold",angle=angle if local else "Hold",strategy=approach if local else "hold",
            uncertainty="Current meal coverage" if approach=="incumbent" else "Local workforce" if "workforce" in missing
                else "Regular attendance and current lunch provision",matched=False)
        result.append(row)
    result.sort(key=lambda r:(not r["local"],-r["score"],-r["coverage"],r["company"].casefold(),r["id"]))
    for i,r in enumerate(result,1):
        if r["local"]:r["rank"]=i
    return result

def metrics(rows):
    a=[r for r in rows if r["local"]]
    cols={k:sum(known(r["fields"][k]) for r in a) for k in facts.REQUIRED}
    return dict(inventory=len(rows),automatic=sum(bool(r["raw_rank"]) for r in rows),
        reviewed=len(a),previous=sum(r["previous"] for r in rows),status=dict(Counter(r["stage"] for r in rows)),
        addresses=len({r["fields"]["address"]["value"] for r in a}),potential=sum(r["potential"] for r in a),
        icp=sum(r["icp"] for r in a),complete=sum(r["complete"] for r in a),qualified=sum(r["qualified"] for r in a),
        approved=sum(r["approved"] for r in a),coverage=cols,populated=sum(cols.values()),possible=len(a)*len(cols),
        professionals=sum(r["buyer_kind"] in ROLES for r in a),roles=dict(Counter(r["buyer_kind"] for r in a)),
        meals=sum(known(r["fields"]["meals"]) for r in a),canteens=sum(r["fields"]["canteen"]["value"]=="Confirmed canteen" for r in a),
        historical=sum(v.get("field")=="workforce" and v["status"]=="Historical" for r in a for v in r["evidence"]),
        events=sum(len(r["current"]) for r in a),negative=sum(e["direction"]=="negative" for r in rows for e in r["signals"]),
        negative_sites=sum(any(e["direction"]=="negative" for e in r["signals"]) for r in rows),
        fill=round(100*sum(cols.values())/(len(a)*len(cols)),1) if a else 0)

def matches(row,kind,q,facet):
    if kind!="inventory" and (not row["local"] or kind!="ranked" and not row["complete"]):return False
    if q.strip().lower() not in " ".join([row["company"]]+[str(f["value"]) for f in row["fields"].values()]).lower():return False
    return dict(all=True,buyer=row["buyer"],signal=bool(row["current"]),missing=bool(row["missing"]),
                workforce=known(row["fields"]["workforce"]),icp=row["potential"],
                incumbent=row["fields"]["canteen"]["value"]=="Confirmed canteen",review=not row["local"],
                complete=row["complete"],local=row["local"],negative=any(e["direction"]=="negative" for e in row["signals"]),
                functional=row["buyer_kind"] in ROLES,top=bool(row["rank"] and row["rank"]<=10))[facet]

def basis(field):
    if not known(field):return field["method"]
    if field.get("basis"):return field["basis"]
    return field["method"].partition(" · ")[0] if field["method"].startswith("Retained review") else field["method"]

def export(rows):
    names="rank company id geography stage score priority confidence coverage buyer_kind opportunity risk uncertainty question angle action missing potential icp qualified approved research_hold as_of decision decision_date raw_rank".split()
    attributes="value status scope observation_date retrieved confidence method url ref".split()
    buf=io.StringIO(newline="")
    writer=csv.writer(buf,quoting=csv.QUOTE_ALL)
    writer.writerow(names+[k+"_"+s for k in FIELDS for s in attributes]+["signal","signal_date","days_old","rank_reason",
         "score_breakdown","source_refs","source_urls","workforce_notes","draft_status"])
    for row in rows:
        values=[row[k] for k in names]+[basis(row["fields"][k]) if s=="method" else row["fields"][k].get(s)
                                      for k in FIELDS for s in attributes]
        values.extend([" | ".join(str(e[k]) for e in row["signals"]) for k in ("value","event_date","age_days")])
        values.extend([row["rank_reason"],row["points"]," | ".join(dict.fromkeys(v["ref"] for v in row["evidence"])),
            " | ".join(dict.fromkeys(v["url"] for v in row["evidence"])),
            " | ".join(dict.fromkeys(v.get("note","") for v in row["evidence"] if v["field"]=="workforce" and v.get("note"))),
            "Research hold" if row["rank"] and row["rank"]<=10 else "No draft"])
        writer.writerow(safe(json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,(list,dict)) else v) for v in values)
    return buf.getvalue().encode("utf-8-sig")
