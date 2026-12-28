"""Private, UTF-8 spreadsheet exports. Schema and dictionary share a single source."""
import csv
import io
import unicodedata

from .ranking import POINTS

FIELDS={
    "observations":"Source-linked, scoped observations and unresolved clues",
    "export_ready":"Complete strict prospect with named candidate",
    "buyer_verified":"Named relevant professional. Authority separate",
    "research_candidate":"Resolved and not excluded","potential":"Potential or strict fit",
    "research_complete":"All seven checks","department":"Normalized function",
    "company_id":"Domain digest with explicit operating entity when separated","run_id":"Immutable research run","revision":"Dated ranking revision",
    "research_priority":"G1 research value out of 100, independent of fit",
    "fit_interpretation":"Evidence sufficiency, verified exclusion or eligibility",
    "priority_basis":"Factors used only to order further research",
    "next_research":"Next internal evidence action, no outreach",
    "dry_run_query":"Suggested query, no external request sent",
    "maximum_reservations":"Upper bound for the next proposed investigation, not a grant",
    "open_categories":"Commercial categories without sufficient evidence",
    "workforce_indicators":"Separate units and source scope, no conversion to site staff",
    "parent_run":"Original run for a recovery child","research_mode":"Evidence origin. Check source timestamps",
    "persona":"Campaign buyer","rank":"Order across distinct assessed employers","shortlist":"Eligible position, up to 10",
    "company":"Legal or candidate name","website":"Resolved employer site","address":"Verified workplace",
    "city":"Campaign city","postcode":"Verified postal area","industry":"Direct activity",
    "estimate":"Local people, including labelled historical figures","minimum":"Supported current site floor",
    "maximum":"Supported current upper bound","original":"Reported staff wording, check scope",
    "level":"A direct, B approximate, C historical, D midpoint, E company, F unknown or conflict",
    "basis":"Method, uncertainty or gap","workforce_confidence":"Strength of local evidence",
    "staffing_clue":"Workload only, no people inferred","site_scope":"Workplace scope of staff evidence",
    "workforce_source":"Direct staff source","staff_as_of":"Report year or measurement, where available",
    "staff_excerpt":"Supporting staff passage","staff_freshness":"Recency classification",
    "staff_conflict":"Conflicting site figures","buyer_scope":"Public role scope",
    "buyer_source":"Direct role link","buyer_date":"Public role source publication if available",
    "buyer_retrieved":"Role retrieval","persona_match":"Current role matches chosen persona",
    "measurement":"Census date where documented","publication":"Workforce source publication",
    "lunch":"Site meal evidence or scope warning","benefits":"Supported employee benefits",
    "buyer":"Public candidate name","role":"Documented role","buyer_status":"Current evidence classification",
    "authority":"Explicit site purchasing responsibility","signals":"Active signal categories",
    "event_dates":"Actual event dates by category","posting_dates":"Vacancy publication only",
    "score":"Commercial priority, maximum 100",**{"points_"+k:"Weighted points for "+k for k in POINTS},
    "explanation":"Evidence and reasons for missing points","confidence":"Independent evidence confidence",
    "completeness":"Seven checks, percent","eligibility":"Commercial gate","qualified":"Real interest required",
    "rationale":"Why this site and why now","risk":"Principal uncertainty","missing":"Checks outstanding",
    "hypothesis":"Internal hypothesis only","next_step":"Internal verification action",
    "sources":"Public evidence URLs","dates":"Source publication and retrieval dates",
    "researched":"Latest research timestamp","as_of":"Ranking reference day"}


from .prospect import WEIGHTS, STAGES

FIELDS.update(prospect_score="Public attractiveness, independent of formal score",prospect_version="Method",
              prospect_basis="Workforce evidence scope",prospect_breakdown="Reasons and evidence URLs",
              prospect_risk="Verification risk",prospect_question="Next public check",sales_questions="Simulation preparation only",
              prospect_priority="Public evidence priority flag",service="Operations confirmation",
              **{"stage_"+k:"Lifecycle · "+k for k in STAGES},**{"public_"+k:"Public points · "+k for k in WEIGHTS})


def safe(value):
    s="" if value is None else str(value)
    s="".join(ch for ch in s if ch in "\r\n\t" or unicodedata.category(ch) not in ("Cc","Cf"))
    if s.lstrip().startswith(("=","+","-","@","＝","＋","－","＠")) or s.startswith(("\t","\r","\n")):
        return "'"+s
    return s


def record(data,row):
    p=row["commercial"]
    run=data["run"]
    staff=p["staff"]
    buyer=p["buyer"]
    claims=row["document"]["claims"]
    signals=p["signals"]
    plan=p["research"]
    pages=row["document"]["pages"]
    public=p["prospect"]
    return dict(prospect_score=public["score"],prospect_version=public["version"],prospect_basis=public["basis"],
        prospect_risk=public["risk"],prospect_question=public["question"],service=public["service"],
        sales_questions=" | ".join(public["questions"].values()),prospect_priority=public["priority"],
        prospect_breakdown=" | ".join(f"{k} {c['points']}/{c['cap']} {c['reason']} "+
            " ".join(x["url"] for x in c["references"]) for k,c in public["components"].items()),
        **{"public_"+k:v["points"] for k,v in public["components"].items()},
        **{"stage_"+k:v for k,v in public["stages"].items()},company_id=p["company_id"],run_id=run["id"],revision=data["ranking"]["revision"],
        **{k:p["statuses"][k] for k in ("export_ready","buyer_verified","research_candidate","potential","research_complete")},
        department=buyer.get("department"),
        observations=" | ".join(f"{c['value']} · {c['scope']} · {c['status']} · {c['url']}" for c in p["observations"]),
        research_priority=plan["priority"],fit_interpretation=plan["assessment"],
        priority_basis=" | ".join(x["reason"] for x in plan["factors"]),next_research=plan["next"],
        dry_run_query=plan["query"],maximum_reservations=plan["maximum"],
        open_categories=" | ".join(x["label"] for x in plan["categories"] if x["status"]!="Supported"),
        workforce_indicators=" | ".join(x["type"]+" · "+x["value"]+" · "+str(x["location"])+
            " · "+str(x["reported"] or x["context_year"] or "undated")+" · "+x["status"] for x in p["indicators"]),
        parent_run=row.get("parent"),research_mode="Synthetic" if data.get("synthetic") else
        "Retained evidence" if row.get("parent") and not row["document"].get("followed_up") else "Saved research",
        persona=run["config"]["persona"],rank=p["rank"],shortlist=p["shortlist"],company=p["name"],
        website="https://"+p["domain"]+"/" if p["resolved"] else "",
        address=p["address"].get("value") or " | ".join(c["value"] for c in p["branches"]),
        city=p["address"].get("city") or " | ".join(c.get("city","") for c in p["branches"]),postcode=p["address"].get("postcode") or " | ".join(c["postcode"] for c in p["branches"]),industry=p["industry"],
        **{k:staff[k] for k in ("estimate","minimum","maximum","original","level","basis","measurement")},
        workforce_confidence=staff["confidence"],publication=(staff["source"] or {}).get("published"),
        staffing_clue=p["capacity"].get("value"),site_scope=staff["scope"],
        workforce_source=(staff["source"] or {}).get("url"),staff_as_of=staff["measurement"] or (staff["source"] or {}).get("report_year"),
        staff_excerpt=(staff["source"] or {}).get("excerpt"),staff_freshness=staff["freshness"],staff_conflict=staff["conflict"],
        buyer_scope=buyer.get("scope"),buyer_source=buyer.get("url"),buyer_date=buyer.get("published"),
        buyer_retrieved=buyer.get("retrieved"),persona_match=buyer.get("match"),
        lunch=p["lunch"],benefits=" | ".join(c["value"] for c in p["meals"]+p["groups"].get("funding",[])
                                            if c["value"] in ("Meal vouchers","Meal subsidy","Employer-funded benefit")),
        buyer=buyer.get("person"),role=buyer.get("role"),buyer_status=buyer.get("classification","Unknown"),
        authority=p["authority"],signals=" | ".join(signals),
        event_dates=" | ".join(f"{k} {c['event']}" for k,c in signals.items() if c.get("event")),
        posting_dates=signals.get("hiring",{}).get("posting_date"),score=p["score"],
        **{"points_"+k:v["points"] for k,v in p["components"].items()},
        explanation=" | ".join(f"{k} {v['points']}/{v['cap']} {v['reason']}" for k,v in p["components"].items()),
        confidence=p["confidence"],completeness=p["completeness"],eligibility=p["tier"],qualified=False,
        rationale=p["why"],risk=p["risk"],missing=" | ".join(p["missing"]),hypothesis=p["hypothesis"],
        next_step=p["next"],sources=" | ".join(sorted({c["url"] for c in claims+pages}|({row["domain_basis"]} if row.get("domain_basis") else set()))),
        dates=" | ".join(sorted({f"{c['url']} {c.get('published') or 'undated'} / {c['retrieved']}" for c in claims+pages})),
        researched=max((c["retrieved"] for c in claims+pages),default=str(run["created"])),as_of=data["ranking"]["asof"])


def export(data,kind):
    output=io.StringIO(newline="")
    writer=csv.writer(output,quoting=csv.QUOTE_ALL)
    fields=dict(FIELDS)
    if data.get("focus"):
        fields.update(assessment_notes="Assisted interpretation and principal risk",
                      verification_step="Proposed check only",evidence_review="Field, scope, acquisition and provenance")
    if kind=="dictionary":
        writer.writerows([("field","definition"),*fields.items()])
    else:
        writer.writerow(fields)
        for row in data["rows"]:
            p=row["commercial"]
            if kind=="ready" and not p["statuses"]["export_ready"]:
                continue
            if kind=="eligible" and not p["eligible"] or kind=="top" and not p["shortlist"]:
                continue
            values=record(data,row)
            if data.get("focus"):
                brief=row["document"].get("briefing",{})
                values.update(city=p["address"].get("city"),website=row.get("domain_basis"),
                    assessment_notes=brief.get("conclusion"),verification_step=brief.get("next"),
                    evidence_review=" | ".join(" · ".join(str(x[k]) for k in ("field","value","basis","method","retrieved","url"))
                                               for x in brief.get("findings",[])))
            writer.writerow(safe(values[k]) for k in fields)
    return output.getvalue().encode("utf-8-sig")
