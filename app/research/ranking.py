"""S4.1. Scores are a dated view, never an approval or expression of interest."""
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json

from .intelligence import assess
from .store import Settings
from .planning import plan
from . import prospect

POINTS=dict(need=25,demand=25,support=15,timing=15,buyer=10,overlap=10)


def score(p, weights, peers, proof=None):
    components={}
    def award(k,n,why,*sources):
        cap=weights[k]
        components[k]=dict(points=(n*cap+POINTS[k]//2)//POINTS[k],cap=cap,reason=why,
                           references=[dict(ref=c["ref"],url=c["url"]) for c in sources if c])
    groups=p["groups"]
    meals={c["value"]:c for c in p["meals"]}
    need=next((meals[v] for v in ("Dissatisfaction","Replacement sought","Partial coverage","No internal canteen") if v in meals),{})
    if not p["site"]:
        need={}
    award("need",25 if need.get("value") in ("Dissatisfaction","Replacement sought") else 12 if need else 0,
          need.get("value","No verified local gap. Check current coverage."),need)
    levels={"Weekday attendance":25,"Regular attendance":15,"Hybrid":5}
    present=max(groups.get("presence",[]),key=lambda c:levels[c["value"]],default={}) if p["site"] else {}
    award("demand",levels.get(present.get("value"),0),present.get("value","Verify recurring attendance by weekday."),present)
    support=meals.get("Meal subsidy") or next(iter(groups.get("funding",[])),{})
    if not p["site"]:
        support={}
    award("support",0 if not support else 7 if support["field"]=="funding" else 15,
          support.get("value","Find evidence of employer funding."),support)
    move=p["signals"].get("move")
    hiring=p["signals"].get("hiring")
    m=0 if not move else 9 if move["days"]<=180 else 4
    h=0 if not hiring else 2 if hiring.get("multi_city") else 6
    award("timing",m+h,("Office change "+str(move["event"]) if move else "No recent verified move")+
          (" · Vacancy "+str(hiring.get("event") or hiring.get("posting_date")) if hiring else " · No current vacancy"),move,hiring)
    buyer=p["buyer"]
    local=buyer.get("scope")=="local"
    points=10 if p["authority"] else 5 if local and buyer.get("match") else 0
    award("buyer",points,"Local authority documented" if points==10 else
          "Local persona match, verify purchasing remit" if points else "Confirm a current local buyer for this persona.",buyer if points else None)
    match=next(((q,c) for q,c in peers if q!=p["domain"] and present.get("weekday")==c.get("weekday")),None)
    award("overlap",10 if proof else 5 if match else 0,
          "Operations confirmed for this workplace and weekday." if proof else f"Same workplace address and attendance day as {match[0]}. Service unconfirmed." if match else
          "No confirmed service or shared address and weekday.",*([proof,p["address"]] if proof else [present,match[1],p["address"]] if match else []))
    p["components"]=components
    p["score"]=sum(c["points"] for c in components.values())
    risk="Verify weekday attendance and service coverage" if not p["missing"] else "Verify "+p["missing"][0]
    if p["tier"]=="Excluded":
        risk="Suppress targeting. Check the site minimum or existing service."
    p["next"]=risk
    if p["branches"]:
        p["next"]="Separate staffing and lunch evidence by office before selecting a workplace"
    elif p["capacity"]:
        p["next"]="Confirm the actual workplace and employee count separately from workload or capacity"
    elif p["staff"]["level"]=="C":
        p["next"]="Confirm current staff at "+(p["staff"]["source"].get("site_evidence") or p["name"])
    p["risk"]="Existing provision may cover demand" if "canteen" in p["lunch"].lower() and "No internal" not in p["lunch"] else risk
    p["hypothesis"]=("Check delivery on uncovered weekdays" if "Partial coverage" in meals else
                     "Check whether the existing canteen covers satellite offices" if "Internal canteen" in meals else
                     "Check whether employer provision extends to this workplace" if
                     p["lunch_scope"] in ("Employer only","Group or entity unresolved") else
                     "Test a subsidized meal option" if "Meal subsidy" in meals else
                     "Check opening-day lunch coverage" if "move" in p["signals"] else
                     "Compare attendance with staffing before estimating demand" if p["capacity"] else
                     "Verify whether earlier staffing levels still support recurring delivery" if p["staff"]["level"]=="C" else
                     "Assess employee-funded lunch at this site" if need else "Establish a local lunch gap first")
    p["why"]=f'{p["name"]} · {p["industry"] or "Industry unverified"} · {p["address"].get("value","Site unverified")}. '+(
        p["staff"]["original"] if p["staff"]["level"] in "ABCD" else "Local total unknown")+(
        " ("+p["staff"]["confidence"]+"). "+p["lunch"]+". "+components["timing"]["reason"]+". ")+(
        buyer.get("value","Buyer still unknown")+". "+p["risk"]+".")


def rank(data,asof=None,weights=None,*,operations=None):
    if not data["run"]:
        return
    asof=asof or datetime.now(timezone.utc).date()
    run=data["run"]
    cfg=Settings.model_validate({**run["config"],**({"weights":weights} if weights is not None else {})})
    digest=sha256(json.dumps(["S4.2",prospect.VERSION,operations or {},str(run["id"]),str(asof),cfg.model_dump(),
        [(r["id"],[(c["ref"],c.get("decision")) for c in r["document"]["claims"]]) for r in data["rows"]]],
        sort_keys=True).encode()).hexdigest()[:20]
    seen=set()
    unique=[]
    for row in sorted(data["rows"],key=lambda r:(-bool(r["id"]),r["domain"])):
        p=assess(row,cfg,asof)
        identity=row["domain"]+("#"+p["org"] if p["operator"] else "")
        aliases={"domain:"+identity,"name:"+p["org"]}
        if seen & aliases:
            continue
        seen.update(aliases)
        p["company_id"]=sha256(identity.encode()).hexdigest()[:20]
        row["commercial"]=p
        unique.append(row)
    peers=defaultdict(list)
    places=defaultdict(list)
    for row in unique:
        p=row["commercial"]
        for branch in p["branches"]:
            places[("Postal area",branch["postcode"])].append(dict(p,staff={"minimum":None}))
        if p["site"]:
            a=p["address"]
            places[("Postal area",a["postcode"])].append(p)
            if p["park"]:
                places[("Business park",p["park"])].append(p)
            for c in p["groups"].get("presence",[]):
                if c.get("weekday"):
                    peers[a["value"].casefold()].append((p["domain"],c))
    for row in unique:
        p=row["commercial"]
        proof=prospect.coverage(p,(operations or {}).get(p["domain"]),asof)
        score(p,cfg.weights,peers.get(p["address"].get("value","").casefold(),[]),proof)
        facts=prospect.facts(p,cfg)
        if proof:
            facts["service"]="Confirmed"
        if p["site"]:
            a=p["address"]
            others=sorted((r["commercial"] for r in unique if r["domain"]!=row["domain"]
                           and r["commercial"]["site"] and r["commercial"]["address"]["postcode"]==a["postcode"]
                           and r["commercial"]["address"]["city"].casefold()==a["city"].casefold()),
                          key=lambda q:(q["address"]["value"].casefold()!=a["value"].casefold(),q["domain"]))
            if others:
                peer=others[0]["address"]
                facts.update(peer=peer,same_address=peer["value"].casefold()==a["value"].casefold())
        p["prospect"]=prospect.evaluate(facts,cfg.prospect_weights)
        recommend(p)
        p["research"]=plan(p,row,cfg)
        row.update(research_complete=p["complete"],commercially_eligible=p["eligible"],
                   buyer_identified=p["statuses"]["buyer_verified"],qualified=False)
    unique.sort(key=lambda r:(-r["commercial"]["score"],not r["commercial"]["eligible"],
                              -r["commercial"]["completeness"],r["domain"]))
    n=0
    for i,r in enumerate(unique,1):
        p=r["commercial"]
        p["rank"]=i
        if p["eligible"]:
            n+=1
        p["shortlist"]=n if p["eligible"] and n<=10 else None
    data["rows"]=unique
    data["ranking"]=dict(version="S4.2",prospect_version=prospect.VERSION,
        stages={k:sum(r["commercial"]["prospect"]["stages"][k] for r in unique) for k in prospect.STAGES},
        planner="G1",revision=digest,asof=str(asof),weights=cfg.weights,eligible=n,shortfall=max(0,10-n),
        clusters=[dict(kind=k,area=a,companies=[p["name"] for p in members],
                       minimum=sum(p["staff"]["minimum"] or 0 for p in members))
                  for (k,a),members in sorted(places.items(),key=lambda x:(-len(x[1]),x[0]))])


def recommend(p):
    """Conditional checks only. Evidence links accompany the observations in each view."""
    if p["tier"]=="Excluded" or p["eligible"]:
        return
    fields={c["field"] for c in p["observations"]}
    if "Internal canteen" in p["lunch"]:
        p.update(next="Check incumbent hours and employee access before estimating uncovered days.",
                 risk="Existing service may already meet demand.",
                 hypothesis="Consider supplemental preorders only for documented gaps on specific days or at satellite offices.")
    elif "group_catering" in fields:
        p.update(next="Verify the plant operator, employee restaurant and shift coverage locally.",
                 risk="Group catering capacity may extend to this site. Local coverage is unknown.",
                 hypothesis="Evaluate a shift handoff only after checking contracts and site access.")
    elif "co_tenant" in fields:
        p.update(next="Confirm operator-specific attendance, breaks and any shared catering agreement.",
                 risk="Co-located entities may have different provision.",
                 hypothesis="Test timed delivery only if one employer has an uncovered break.")
    elif p["groups"].get("hybrid_policy"):
        p.update(next="Check local staffing and overlapping office days before assessing lunch provision.",
                 risk="Hybrid arrangements can reduce weekday overlap.",
                 hypothesis="Consider variable-volume team-day orders if enough employees attend.")
