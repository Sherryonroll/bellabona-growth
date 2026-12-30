"""One ranked evidence projection shared by the console, exports and draft handoff."""
import csv
import io
import json
import re
from datetime import date

from .exports import safe
from .intelligence import PERSONAS
from .lead_facts import VALID, REQUIRED, aliases, iso

WEIGHTS=dict(workforce=25,workplace=15,lunch=20,timing=10,buyer=10,geography=10,evidence=10)
ACTIONS=dict(website="Verify the employer's own site.",address="Confirm the operating address and local entity.",
    workforce="Find a dated, site-specific staff count and weekday attendance.",
    industry="Check the employer's activity.",canteen="Check canteen access, providers and uncovered days.",
    buyer="Verify a current professional and their local role.")


def address_city(address,cfg,*,reviewed=False):
    # A city mentioned in a street name cannot set the buyer's territory.
    for city in aliases(cfg):
        suffix=r"(?:-[\w-]+| · [\w-]+)?" if reviewed else ""
        match=re.search(r"(?:^|[,\s])("+re.escape(city)+r")"+suffix+r"\s*$",address,re.I)
        if match:
            return match[1]
    return None


def project(profile,doc,cfg,today=None):
    today=today or date.today()
    fields={k:v.copy() for k,v in doc["fields"].items()}
    for value in fields.values():
        day=iso(value["retrieved"])
        published=iso(value["published"])
        if value["status"] in VALID and (not day or not 0<=(today-day).days<=365 or
                                         published and not 0<=(today-published).days<=365):
            value.update(status="Historical",confidence="Limited")
    def ok(k):
        return fields[k]["status"] in VALID and bool(fields[k]["ref"])
    place=fields["address"]
    reviewed=bool(profile.get("legacy_rank") and profile.get("hold"))
    local=bool(ok("address") and ok("website") and not profile.get("ambiguous") and
        (address_city(place["value"],cfg,reviewed=reviewed) or cfg.scope=="radius" and place.get("distance") is not None
          and 0<=place["distance"]<=cfg.radius))
    buyer=fields["buyer"]
    manager=bool(re.search("geschäftsführ|managing director",buyer.get("role",""),re.I))
    personas=[cfg.persona]+(cfg.plan.buyers if getattr(cfg,"plan",None) else [])
    match=any(re.search(PERSONAS[persona],buyer.get("role",""),re.I) for persona in personas)
    relevant=bool(ok("buyer") and buyer.get("person") and buyer.get("role") and
                  not re.search(r"(?i)global|recruit|historical|\b20\d\d\b",buyer["role"]))
    staff=fields["workforce"]
    lo,hi=staff.get("lower"),staff.get("upper")
    max_size=getattr(cfg,"maximum",None)
    above=bool(lo and lo>=cfg.minimum and (not max_size or hi and hi<=max_size))
    supported=bool(ok("workforce") and above)
    below=bool(ok("workforce") and (hi and hi<cfg.minimum or max_size and lo and lo>max_size))
    provision=fields["canteen"]
    gap=ok("canteen") and provision["value"]=="Confirmed absence"
    incumbent=ok("canteen") and provision["value"]=="Confirmed canteen"
    external=ok("meals") and fields["meals"]["value"]=="External lunch provision"
    signals=[]
    for event in doc["signals"]:
        e=event.copy()
        stamp=iso(e["event_date"])
        if stamp:
            e["age_days"]=(today-stamp).days
            if e["status"]=="Current verified event" and not 0<=e["age_days"]<=e["window"]:
                e.update(status="Historical event",reason="Event expired since collection")
        signals.append(e)
    current=[s for s in signals if s["status"]=="Current verified event" and local]
    missing=[k for k in REQUIRED if not ok(k) or (k=="buyer" and not relevant)]
    complete=local and not missing
    fit=bool(local and supported and staff["status"]=="Verified" and ok("industry") and gap and ok("attendance") and not external)
    conflict=any(f["status"]=="Conflicting" for f in fields.values())
    potential=bool(local and supported and ok("industry") and not conflict and not below)
    authority=bool(relevant and buyer.get("authority") is True)
    eligible=bool(profile.get("legal") and fit and relevant and match and not conflict and not incumbent and not profile.get("hold"))
    points=dict.fromkeys(WEIGHTS,0)
    if local:
        points["workforce"]=(15 if staff["confidence"]=="Limited" else 25 if lo>=100 and hi and hi<=500 else 20) if supported else (
            12 if staff["status"]=="Historical" and above else 0)
        points["workplace"]=5+5*int(ok("industry"))+5*int(ok("attendance"))
        points["lunch"]=(15 if gap and not external else 0)+(5 if gap and ok("meals")
            and fields["meals"]["value"]=="Meal subsidy" and fields["meals"]["scope"]=="Workplace" and not external else 0)
        points["timing"]=10 if len({s["value"] for s in current})>1 and len({s["url"] for s in current})>1 else 6 if current else 0
        points["buyer"]=(10 if authority else 8 if match else 3 if manager else 5) if relevant else 0
        points["geography"]=10 if address_city(place["value"],cfg.model_copy(update={"scope":"core"}),reviewed=reviewed) else 5
        if getattr(cfg,"regional",False) and ok("meals") and not incumbent and not external and provision["status"]!="Conflicting":
            if fields["meals"]["value"]=="Meal subsidy" and not gap:points["lunch"]=5
    points["evidence"]=sum(2 if fields[k]["status"]=="Verified" else 1 if ok(k) else 0
                           for k in ("website","industry","workforce","canteen","buyer"))
    confidence="High" if complete and not conflict and all(fields[k]["confidence"]=="High" for k in REQUIRED) else (
        "Moderate" if local and not conflict and len(missing)<=2 else "Limited")
    score=sum(points.values())
    stage=("Discovery" if not local else "Outside size" if below else "Resolve conflict" if conflict else
           "Coverage review" if incumbent or external else "ICP supported" if fit else
           "Potential" if potential else "Research")
    risk=("Verify the operating employer." if not local else "Resolve contradictory site evidence." if conflict else
          "Outside the selected workforce range." if below else "Existing service may already meet the need."
          if incumbent or external else ACTIONS[missing[0]] if missing else "Participation and budget are unknown.")
    opportunity=("Check meal coverage after a workplace change." if any(c["value"]=="Office change" for c in current)
                 else "Investigate alternatives to an internal canteen." if gap and not external else
                 "Check documented meal arrangements before suggesting changes." if ok("meals") or incumbent else
                 "Test recurring demand at a supported site." if potential else
                 "Validate weekday attendance." if local else "Establish a local workplace first.")
    next_action=(risk if not local or conflict or below or incumbent or external else
                 ACTIONS[missing[0]] if missing else "Check weekday attendance and purchasing responsibility.")
    angle=("Coverage on days or shifts outside existing service" if incumbent or external else
           "Coordination of shared office lunches" if ok("meals") else "Lunch on shared team days")
    refs=dict(workforce=["workforce"],workplace=["address","industry","attendance"],lunch=["canteen","meals"],
              buyer=["buyer"],geography=["address"],evidence=["website","industry","workforce","canteen","buyer"])
    trace={k:[fields[f]["ref"] for f in keys if ok(f) or k=="workforce" and fields[f]["status"]=="Historical"]
           if points[k] else [] for k,keys in refs.items()}
    trace["timing"]=[s["ref"] for s in current]
    extended={}
    if getattr(cfg,"plan",None):
        extended=dict(discovery=profile.get("discovery",{}),research=doc.get("research",{}),
                      staff_rows=doc.get("staff_rows",[]))
    if getattr(cfg,"regional",False):
        from .area_market import scope,place
        geo=doc.get("boundary","Unverified")
        if local:
            geo="City" if points["geography"]==10 else "Surrounding region"
        elif ok("address") and not address_city(place_value:=fields["address"]["value"],cfg,reviewed=reviewed):
            geo="Outside" if not place(place_value,cfg) else "Unverified"
        positives=[f"{label} +{points[k]}" for k,label in (
            ("workforce","site workforce"),("workplace","workplace"),("lunch","meal opportunity"),
            ("timing","current signals"),("buyer","professional"),("geography","geography"),("evidence","field evidence"))
            if points[k]]
        extra_clue=profile.get("clue") or {}
        extended.update(geography=geo,research_scope=scope(cfg),previously_seen=bool(profile.get("known_before")),
            resolution="Official site supported" if ok("website") else "Identity needs review",
            discovery_clue=extra_clue,rank_reason=", ".join(positives) or "No supported score factors",
            buyer_kind=buyer.get("kind") or ("Professional, authority unknown" if relevant else buyer["status"]),
            geography_basis="Address and municipality boundary" if local else "Confirm operating location")
    return dict(**extended,id=profile["id"],company=profile["name"],fields=fields,discovered=True,local=local,complete=complete,
                group="Discovery" if not local else "Outside size" if below else "Local research",
                coverage=round(100*(6-len(missing))/6),missing=missing,buyer=relevant,authority=authority,
                matched=match,icp=fit,potential=potential,qualified=False,eligible=eligible,approved=False,stage=stage,
                score=score,points=points,trace=trace,confidence=confidence,opportunity=opportunity,risk=risk,
                action=next_action,angle=angle,current=current,signals=signals,observations=doc["observations"],
                priority="High" if score>=70 else "Medium" if score>=40 else "Low",legacy_rank=profile.get("legacy_rank"),
                question="Which weekdays or shifts, if any, lack suitable meal coverage?" if incumbent or external else
                         "How many employees are usually on site at lunchtime?",origin=profile.get("origin","Discovery"),
                as_of=today.isoformat(),research_hold=not eligible,rank=None)


def rank(rows):
    ordered=sorted(rows,key=lambda r:(not r["local"],r["stage"]=="Outside size",
                                      -r["score"],-r["coverage"],r["company"].casefold(),r["id"]))
    for n,r in enumerate(ordered,1):
        r["rank"]=n if r["local"] else None
    return ordered


def select(rows,kind="inventory",q="",facet="all"):
    if rows and rows[0].get("commercial"):
        from .commercial import matches
        return [r for r in rows if matches(r,kind,q,facet)]
    def matches(r):
        if q.strip().lower() not in (" ".join([r["company"]]+[str(f["value"]) for f in r["fields"].values()])).lower():
            return False
        return dict(all=True,buyer=r["buyer"],signal=bool(r["current"]),missing=bool(r["missing"]),
                    workforce=r["fields"]["workforce"]["status"] in VALID,icp=r["icp"],
                    incumbent=r["fields"]["canteen"]["value"]=="Confirmed canteen",
                    review=r["research_hold"],complete=r["complete"],local=r["local"])[facet]
    return [r for r in rows if (kind=="inventory" or r["local"] and (kind=="ranked" or r["complete"])) and matches(r)]


def export(rows):
    base="rank company id origin group stage priority score confidence coverage missing local complete icp buyer authority eligible qualified approved research_hold opportunity risk action angle question as_of".split()
    regional="geography research_scope geography_basis resolution previously_seen discovery_clue buyer_kind rank_reason".split() if any("geography" in r for r in rows) else []
    base+=regional
    attributes="value status url ref retrieved published confidence scope method excerpt".split()
    names=[*REQUIRED,"meals","attendance"]
    out=io.StringIO(newline="")
    writer=csv.writer(out,quoting=csv.QUOTE_ALL)
    details=["discovery_source","discovery_reason","commercial_relevance","initial_fields","initial_gaps","buyer_matches_preference","planned_next_cost",
             "research_units","fields_recovered","open_reasons","meal_scope","signal_periods"] if any("research" in r for r in rows) else []
    writer.writerow(base+[n+"_"+a for n in names for a in attributes]+["points_"+k for k in WEIGHTS]+
                    ["workforce_basis","current_signals","signal_detail","score_references","observations"]+details)
    for row in rows:
        values=[row[k] for k in base]+[row["fields"][n].get(a) for n in names for a in attributes]
        values.extend(row["points"][k] for k in WEIGHTS)
        values.extend([row["fields"]["workforce"].get("basis") or row["fields"]["workforce"]["method"],
                       len(row["current"]),row["signals"],row["trace"],row["observations"]])
        if details:
            p=row.get("research",{})
            d=row.get("discovery",{})
            values.extend([d.get("source",""),d.get("reason",""),d.get("relevance",""),
                           d.get("confirmed",[]),p.get("initial",[]),row["matched"],p.get("next_cost"),p.get("reserved",0),p.get("recovered",[]),
                           p.get("remaining",{}),row["fields"]["meals"]["scope"],[e.get("period","") for e in row["signals"]]])
        writer.writerow(safe(json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,(list,dict)) else v) for v in values)
    return out.getvalue().encode("utf-8-sig")


def handoff(rows,cfg):
    items=[]
    for row in select(rows,"ranked")[:10]:
        f=row["fields"]
        address=f["address"]["value"]
        company=row["company"]
        buyer=f["buyer"] if row["buyer"] else {}
        evidence=[dict(id=v["ref"],url=v["url"],observed=v["retrieved"][:10],label=k,fact=v["excerpt"])
                  for k,v in f.items() if v["ref"]]
        facts=[dict(text=f"{address} · {company}",evidence=[f["address"]["ref"],f["website"]["ref"]])]
        if buyer:
            facts.append(dict(text=buyer["value"],evidence=[buyer["ref"]]))
        signal=row["current"][0] if row["current"] else {}
        if row.get("commercial"):
            evidence=[dict(id=v["ref"],url=v["url"],observed=v["retrieved"][:10],
                           label=v["field"],fact=v["excerpt"]) for v in {
                            v["ref"]:v for v in row["evidence"] if v["status"] in VALID}.values()]
            if signal:
                signal=dict(signal,interpretation=f"{signal['value']} · {signal['age_days']} days at review, no intent established")
        items.append(dict(row,key=row["id"],workplace=address,city=address_city(address,cfg,reviewed=bool(row["legacy_rank"])) or f["address"].get("city") or cfg.city,
            website=f["website"]["value"],industry=f["industry"]["value"],canteen=f["canteen"]["value"],
            meals=f["meals"]["value"],estimate=f["workforce"]["value"],method=f["workforce"]["method"],
            role=buyer.get("role"),person=buyer.get("person"),professional_source=buyer.get("url"),
            evidence=evidence,verified_facts=facts,sources=list(dict.fromkeys(e["url"] for e in evidence)),
            rationale=row["opportunity"],completeness=row["coverage"],signal=signal.get("value","None verified"),
            signal_date=signal.get("event_date"),signal_detail=signal.get("interpretation","None verified"),
            current_signals=row["current"],draft_only=True,components=row["points"],persona=cfg.persona,
            hypothesis=row["opportunity"],possible_objections=[row["risk"]],value_proposition=row["angle"]))
    return items
