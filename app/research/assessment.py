"""Assessment intelligence. Preserve the formal S4.2 evidence tier separately."""
import csv
import io
import re
from copy import deepcopy

from . import prospect
from .exports import safe


def questions(r):
    name=r["name"]
    body=" ".join([r.get(k) or "" for k in ("industry","benefits","lunch","scale","workplace")])
    result=[]
    if re.search(r"two shared|shared lunch|gemeinsame|lunch.*per week",body,re.I):
        result.extend(["How are the shared lunches organized and funded?",
                       "How many people participate on each existing day?",
                       "Is any other weekday underserved?"])
    elif re.search("hybrid|remote|Homeoffice|client placements",body,re.I):
        result.extend(["Which days have the greatest overlap between teams?",
                       "How many people work at customer sites on those days?",
                       "Could flexible ordering accommodate changes in attendance?"])
    elif re.search("plant|production|workshop|manufactur|printing|factory|shift|turbine",body,re.I):
        result.extend(["Which shifts have meal access?", "When do production and office breaks overlap?",
                       "Can scheduled deliveries reach each break area?"])
    elif re.search("orchestr|performer",body,re.I):
        result.extend(["When do rehearsals bring the full ensemble together?", "Which days involve travel?"])
    elif re.search("outdoor|field work",body,re.I):
        result.extend(["How many field staff return to the office at lunch?", "Which weekdays bring office and field teams together?"])
    elif re.search("canteen|Kantine",body,re.I):
        result.extend(["Which teams are eligible for the existing service?", "Do its hours cover every shift?"])
    else:
        result.extend(["On which days do the most teams work together?", "What meal arrangements cover those days?"])
    if r.get("buyer"):
        result.append("Which local decisions fall within the remit of "+r["buyer"].split(" · ")[-1]+"?")
    else:
        result.append("Who coordinates workplace benefits for "+name+"?")
    if r.get("scale") and r["scale"]!="Unknown":
        result.append("What is the current employee count at "+name+"’s workplace, excluding other locations?")
    else:
        result.append("How many employees are based at "+name+"’s operating address?")
    return result[:5]


def align(record, *, estimate=False, canteen="Unknown",decision=False, locality=None):
    r=deepcopy(record)
    p=r["prospect"]
    site=p["stages"]["verified_local"]
    r["municipality"]=locality if site else None
    r["canteen"]=canteen
    r["site_estimate"]=r["scale"] if estimate and site else None
    r["decision_maker"]=r.get("buyer") if decision else None
    checks={"website":bool(r["domain"] and "." in r["domain"] and " " not in r["domain"]),
            "operating address":site,"local estimate":bool(r["site_estimate"]),
            "industry":bool(r["industry"] and r["industry"]!="Unknown" and site),
            "canteen status":canteen in ("Present","Absent"),
            "named decision-maker":bool(r["decision_maker"])}
    gaps=[key for key,ok in checks.items() if not ok]
    r.update(gaps=gaps,assessment_complete=not gaps,assessment_ready=not gaps and p["stages"]["potential"],
             assessment_percent=round(100*sum(map(bool,checks.values()))/len(checks)),
             sales_questions=questions(r),qualified=False)
    return r


def project(seed, audit, decisions, cfg):
    """Project a new version from retained facts and separate evidence-bound decisions."""
    r=deepcopy(seed)
    facts=deepcopy(r.pop("facts",{}))
    before=r["prospect"]
    byref={c["ref"]:c for c in audit["decisions"] if c["outcome"]!="REJECTED"}
    choices={event["choice"] for event in decisions if event["action"] in ("accept","correct")}
    accepted=[c for c in byref.values() if c["outcome"]=="ACCEPTED"]
    for event in decisions:
        if event["action"] in ("accept","correct"):
            accepted.append(byref[event["choice"]])
    for c in accepted:
        if c["url"] not in r["urls"]:
            r["urls"].append(c["url"])
        reviewed=c["ref"] in choices
        if c["field"]=="buyer" and (reviewed or not r.get("buyer")) and c.get("person"):
            r["buyer"]=c["value"]
            facts["buyer"]=dict(c,classification="Documented professional")
        if c["field"]=="company_staff":
            r["company_workforce"]=c["value"]+" · employer only"
        if c["field"]=="frequency":
            r["lunch"]=c["value"]+" · employer only, coverage unknown"
            facts.update(incumbent=True,risk="Existing provision. Check actual coverage.")
        if c["field"]=="address" and (reviewed or (not facts.get("address") and not before["stages"]["verified_local"])):
            area=prospect.area(cfg,c["city"])
            if area["included"]:
                r["workplace"]=c["value"]
                facts.update(address=c,area=area,local=True,resolved=True)
    # Previously reviewed registers retain all original component evidence.
    if "minimum" in facts:
        p=prospect.evaluate(facts,cfg.prospect_weights)
    else:
        p=deepcopy(before)
        extra=prospect.evaluate(dict(facts,minimum=cfg.minimum),cfg.prospect_weights)
        for k in ("buyer","workplace"):
            if extra["components"][k]["points"]>p["components"][k]["points"]:
                p["components"][k]=extra["components"][k]
        p["score"]=sum(c["points"] for c in p["components"].values())
        if facts.get("local"):
            p["stages"].update(verified_local=True,candidate=True)
        if facts.get("incumbent"):
            p.update(incumbent=True,risk=facts["risk"])
    r.update(prospect=p,priority=p["priority"])
    buyer=r.get("buyer") or ""
    senior=bool(re.search(r"Head of|Leitung|Manager|Geschäftsführ|Director|Standortleit",buyer,re.I))
    moved=bool(facts.get("address") and before["stages"]["verified_local"] and
               r["workplace"]!=seed["workplace"])
    if moved:
        p["stages"]["potential"]=False
        p["stages"].update(complete=False,export_ready=False)
        r.update(eligible=False,lunch="Unknown at corrected workplace",scale="Previous site only · verify")
        for key in ("workforce","lunch","geography","timing"):
            p["components"][key].update(points=0,references=[],reason="Recheck the corrected workplace")
        p["score"]=sum(c["points"] for c in p["components"].values())
    result=align(r,estimate=bool(seed.get("site_estimate")) and not moved,canteen="Unknown" if moved else seed.get("canteen","Unknown"),
                 decision=senior or bool(seed.get("decision_maker")),
                 locality=(facts.get("address") or {}).get("city") or seed.get("municipality"))
    if seed.get("decision_maker") and seed.get("buyer")==buyer:
        result["decision_maker"]=seed["decision_maker"]
    result["recommendation"]=("Check "+", ".join(result["gaps"][:2]) if result["gaps"] else "Review commercial priority")
    return result


COLUMNS = dict(id="Stable inventory key",name="Employer or unresolved label",domain="Website or known limitation",
    municipality="Supported municipality",workplace="Workplace evidence",industry="Industry or sector clue",
    company_workforce="Employer-wide indication with no local allocation",site_estimate="Labelled estimate, never an audited census",scale="Original workforce observation and scope",
    canteen="Present, Absent or Unknown at the site",lunch="Additional provision evidence",
    buyer="Public professional and role",decision_maker="Defensible public decision role, authority not implied",
    authority="Purchasing responsibility",signals="Supported hiring or movement evidence, if available",
    score="P1 public evidence points",priority="Research priority",confidence="Evidence confidence",
    potential="Provisional customer screen",assessment_complete="All six enrichment checks",
    assessment_ready="Complete and provisional fit",eligible="Separate prior strict fit status",
    qualified="Genuine interest never inferred",gaps="Missing assessment fields",reason="Strongest P1 evidence",
    hold="Research hold, not a sales target",obstacle="Principal uncertainty",next="Next evidence check",sales_questions="Internal discovery questions",
    reference_day="Assessment date",sources="Public URLs",support="Scoring references")
COLUMNS.update({"score_"+k:"P1 contribution for "+k for k in prospect.WEIGHTS})


def export(records, dictionary=False):
    buf=io.StringIO(newline="")
    writer=csv.writer(buf,quoting=csv.QUOTE_ALL)
    if dictionary:
        writer.writerows([("field","definition"),*COLUMNS.items()])
    else:
        writer.writerow(COLUMNS)
        for r in records:
            p=r["prospect"]
            details=" | ".join(k+" "+c["reason"]+" "+" ".join(x["url"] for x in c["references"])
                               for k,c in p["components"].items() if c["points"])
            why=" + ".join(f"{k} {c['points']}" for k,c in p["components"].items() if c["points"])
            row=dict(r,score=p["score"],confidence=p["confidence"],reason=why or p["strongest"],hold=p["hold"],obstacle=p["risk"],
                     potential=p["stages"]["potential"],authority="Unconfirmed",support=details,
                     sources=" | ".join(r["urls"]),gaps=", ".join(r["gaps"]),
                     signals=p["components"]["timing"]["reason"] if p["components"]["timing"]["points"] else "Unknown",
                     sales_questions=" | ".join(r["sales_questions"]))
            row.update({"score_"+k:c["points"] for k,c in p["components"].items()})
            writer.writerow(safe(row.get(k)) for k in COLUMNS)
    return buf.getvalue().encode("utf-8-sig")
