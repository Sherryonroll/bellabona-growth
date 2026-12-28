"""Read-only, dated commercial projections of immutable employer evidence."""
import re
from collections import defaultdict
from .events import stamp
from .subjects import key
from .workforce import indicators, integer, NUM


def age(value, asof):
    day=stamp(str(value or "").split("T")[0])
    return (asof-day).days if day else None


def fresh(c, asof, window=365):
    for value in (c["retrieved"],c.get("published")):
        if value and not 0 <= (age(value,asof) if age(value,asof) is not None else -1) <= window:
            return False
    return True


def workforce(claims,asof):
    base=dict(level="F",confidence="Unknown",minimum=None,maximum=None,estimate=None,
              basis="No single supported site count",conflict=False,freshness="Unknown",
              measurement=None,original=None,scope=None,source=None)
    local=[c for c in claims if c["field"]=="local" and c.get("scope")=="site"]
    if any(c["status"]=="conflict" for c in local):
        return dict(base,conflict=True,basis="Conflicting site counts")
    dated=[]
    for c in local:
        when=re.search(r"(?i)\b(?:stand|as of|zum)[: ]+((?:\d{1,2}\.){2}20\d\d|20\d\d(?:-\d\d-\d\d)?)\b",c["excerpt"])
        measurement=c.get("measurement_date") or (when[1] if when else None)
        year=c.get("report_year")
        if c["status"]!="supported":
            # A single past census with explicit scope may inform history, never a floor.
            if not (measurement and c.get("independent") is False and c.get("kind") in ("approximate","exact")
                    and re.search(r"(?i)standort|site",c["excerpt"])
                    and not re.search(r"(?i)plan|soll|weltweit|global|kunde|nicht|kein|mehrere|employer|scope unresolved|third-party|forecast|jobs|vacanc|künftig|maximum|projected",c["excerpt"]+" "+c["reason"])):
                continue
        if measurement and (int(re.search(r"20\d\d",measurement)[0])>asof.year or (age(measurement,asof) or 0)<0):
            continue
        historical=bool(year or measurement or not fresh(c,asof))
        lo,hi=c.get("lower"),c.get("upper")
        estimate=c.get("approximate") or c.get("reported") or c.get("exact_site")
        basis=c["reason"]
        level="B" if c.get("approximate") else "A"
        if lo and hi and lo!=hi:
            level="D"
            estimate=(lo+hi)//2
            basis=f"Midpoint of stated site interval {lo}–{hi}. Actual total may lie anywhere in the interval."
        if historical:
            level="C"
            basis+=f" Historical only · {measurement or year or c.get('published') or c['retrieved']}"
        if not (lo or hi or estimate):
            continue
        dated.append(dict(base,level=level,minimum=None if historical else lo,maximum=None if historical else hi,
                          estimate=estimate,basis=basis,measurement=measurement,original=c["value"],scope=c["scope"],
                          confidence={"A":"Direct","B":"Approximate","C":"Historical","D":"Derived"}[level],
                          freshness="Historical" if historical else "Current source",source=c))
    if len(dated)>1:
        current=[x for x in dated if x["level"]!="C"]
        if len(current)==1:
            return current[0]
        if not current and all(x["source"].get("report_year") for x in dated):
            return max(dated,key=lambda x:x["source"]["report_year"])
        return dict(base,conflict=True,basis="Multiple site figures need reconciliation")
    if dated:
        return dated[0]
    group=next((c for c in claims if c["field"] in ("company_staff","global") and c["status"]=="supported"),None)
    if group:
        return dict(base,level="E",basis="Company only. No local allocation.",source=group,scope=group.get("scope"),original=group["value"])
    return base


PERSONAS={"Office Manager":"office|büroleitung","Workplace Manager":"workplace|facilit|standort",
          "HR / People and Culture":"personal|people|human resources|hr\\b",
          "Procurement":"procurement|einkauf","Finance / CFO":"finanz|finance|cfo",
          "Managing Director":"geschäfts|managing director|ceo"}


def people(claims,persona,asof):
    result=[]
    for c in claims:
        if c["field"]!="buyer" or not c.get("person") or not c.get("role"):
            continue
        recruiter=bool(re.search("recruit|talent acquisition|bewerbung",c["role"]+" "+c["excerpt"],re.I))
        match=bool(re.search(PERSONAS[persona],c["role"],re.I))
        current=c["status"]=="supported" and c.get("current_role") and fresh(c,asof)
        local=c.get("scope")=="local"
        authority=bool(current and local and not recruiter and c.get("authority")=="Documented")
        relevant=bool(current and not recruiter and (authority or c.get("direct") or (local and match)))
        status=("Recruiting contact" if recruiter else "Historical professional" if not fresh(c,asof)
                else "Unresolved role" if not current else "Confirmed purchasing authority" if authority
                else "Relevant candidate" if relevant else "Verified professional")
        result.append(dict(c,classification=status,confirmed=authority,candidate=relevant,match=match))
    return sorted(result,key=lambda p:(not p["confirmed"],not p["candidate"],not p["match"],p["scope"]!="local",p["person"]))


def assess(row,cfg,asof):
    doc=row["document"]
    claims=[c for c in doc["claims"] if c.get("decision") not in ("reject","flag")
            and c["source"]=="extract" and c.get("excerpt") and c.get("ref")]
    groups=defaultdict(list)
    for c in claims:
        if c["status"]=="supported" and fresh(c,asof):
            groups[c["field"]].append(c)
    def single(field):
        return groups[field][0] if len(groups[field])==1 else {}
    legal=single("legal")
    address=single("address")
    resolved=bool((legal or row.get("domain_basis")) and not row.get("ambiguous"))
    branches=[c for c in claims if c["field"]=="address" and c["status"]=="conflict" and fresh(c,asof)
              and re.search(r"/(standorte|locations|offices)/",c["url"])]
    multiple=len({c["url"] for c in branches})>1 and len({c["postcode"] for c in branches})>1
    from .prospect import area
    location=area(cfg,address.get("city"),address.get("distance_km"))
    site=bool(resolved and address and location["included"] and not any(c["field"]=="address" and c["status"]=="conflict" for c in claims))
    staff=workforce(claims,asof)
    contacts=people(claims,cfg.persona,asof)
    for hint in doc.get("role_hints",[]):
        if hint.get("person") and hint.get("role") and not any(p["person"]==hint["person"] for p in contacts):
            contacts.append(dict(hint,value=hint["person"]+" · "+hint["role"],candidate=False,confirmed=False,
                classification=hint.get("classification","Recruiting contact"),scope="Unconfirmed"))
    buyer=next((p for p in contacts if p["candidate"] and resolved),{})
    industry=single("industry").get("value")
    meals=groups["lunch"]+groups["provision"]
    values={c["value"] for c in meals}
    conflict=any(c["field"]=="lunch" and c["status"]=="conflict" for c in claims)
    conflict|=bool("No internal canteen" in values and values & {"Internal canteen","Partial coverage","Adequate service"})
    conflict|=bool("Adequate service" in values and values & {"Dissatisfaction","Replacement sought"})
    if conflict:
        meals=[]
        values=set()
    scope="Site" if meals and site else "Employer only" if meals or groups["employer_lunch"] else "Unknown"
    if scope=="Employer only" and (not resolved or row.get("ambiguous")):
        scope="Group or entity unresolved"
    if not site:
        meals=[]
        values=set()
    gap=values & {"No internal canteen","Partial coverage","Dissatisfaction","Replacement sought"}
    threshold=max(50,cfg.minimum)
    below=staff["maximum"] is not None and staff["maximum"]<threshold
    adequate="Adequate service" in values
    minimum=(staff["minimum"] or 0)>=threshold
    blockers={"employer":resolved,"legal identity":bool(legal),"workplace":site,"industry":bool(industry),
              "site minimum":minimum,"lunch gap":bool(gap),"relevant buyer":bool(buyer)}
    missing=[k for k,v in blockers.items() if not v]
    if below or adequate:
        tier="Excluded"
    elif all(v for k,v in blockers.items() if k!="relevant buyer"):
        tier="Strictly eligible"
    elif site and not conflict and (minimum or (staff["estimate"] or 0)>=threshold) and not (
            staff["minimum"] and staff["minimum"]<threshold):
        tier="Potential fit"
    else:
        tier="Research required"
    signals={}
    for kind,limit,meaning in (("move",min(cfg.move_days,365),"Check provision after the office change"),
                                ("hiring",cfg.hiring_days,"Check whether on-site teams are growing")):
        for c in groups[kind]:
            dt=c.get("event") or (c.get("posting_date") if kind=="hiring" else None)
            days=age(dt,asof)
            if resolved and days is not None and 0<=days<=limit and days<signals.get(kind,{}).get("days",999):
                signals[kind]=dict(c,days=days,interpretation=meaning,confidence="Direct dated wording")
    for c in groups["policy"]+groups["provision"]+groups["lunch"]:
        if c["value"] not in {"Return to office","Benefit expansion","Consolidation","Workplace expansion","Catering change","Meal subsidy",
                              "Dissatisfaction","Replacement sought"} or not site:
            continue
        from .events import event_date
        dt=event_date(c["excerpt"])
        if dt and 0<=(asof-dt).days<=180 and not re.search(r"(?i)geplant|wird|will |künftig|proposed|former|bis zum|deadline",c["excerpt"]):
            signals.setdefault(c["value"],dict(c,event=dt.isoformat(),days=(asof-dt).days,
                interpretation="Verify how this change affects weekday provision",confidence="Dated local wording"))
    known_lunch=bool(values & {"Internal canteen","No internal canteen","Partial coverage","Adequate service","External provider"})
    complete=[resolved,bool(legal),site,bool(industry),minimum or below,known_lunch,bool(buyer)]
    confidence="High" if all(complete) else "Moderate" if site and (minimum or industry) else "Limited"
    capacity=next((c for c in claims if c["field"]=="capacity" and c.get("unit")=="FTE" and
                   c.get("scope") in ("site","headquarters")),{})
    if not capacity:
        capacity=next((c for c in claims if c.get("scope")=="capacity" and c.get("site_evidence")),{})
    if capacity and (count:=re.search(NUM,capacity["value"])):
        capacity=dict(capacity,quantity=integer(count[0]))
    employer_meals=" · ".join(sorted({c["value"] for c in groups["employer_lunch"]}))
    lunch=" · ".join(sorted(values)) or (employer_meals+" · Employer only" if employer_meals and scope=="Employer only" else scope)
    observations=[c for c in doc["claims"] if c.get("decision") not in ("reject","flag")
                  and c["field"] in ("co_tenant","group_catering","ownership","shift_plan","hybrid_policy",
                                     "employer_lunch","funding","department","recruiting","operations","benefits")
                  and c.get("scope") and c.get("ref")]
    statuses=dict(discovered=True,research_candidate=resolved and tier!="Excluded",
                  potential=tier in ("Potential fit","Strictly eligible"),research_complete=all(complete),
                  buyer_verified=bool(buyer),authority=bool(buyer.get("confirmed")),qualified=False,
                  export_ready=tier=="Strictly eligible" and all(complete) and bool(buyer))
    return dict(name=legal.get("value",row["name"]),domain=row["domain"],resolved=resolved,site=site,capacity=capacity,
                statuses=statuses,operator=bool(legal.get("operator")),observations=observations,
                address=address if site else {},branches=branches if resolved and multiple else [],indicators=indicators(claims),
                industry=industry,staff=staff,contacts=contacts,buyer=buyer,
                authority=bool(buyer.get("confirmed")),tier=tier,missing=missing,signals=signals,
                complete=all(complete),completeness=round(100*sum(complete)/len(complete)),confidence=confidence,
                lunch="Conflict" if conflict else lunch,lunch_scope=scope,
                meals=meals,groups=dict(groups),qualified=False,eligible=tier=="Strictly eligible",
                park=single("park").get("value") if site else None,
                org=key(legal.get("value",row["name"])) or row["domain"])
