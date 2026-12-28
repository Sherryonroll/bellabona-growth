"""Supervised register projection. No implicit reads across runs or workspaces."""
from collections import defaultdict
import csv
import io
import re

from . import prospect
from .exports import safe
from .intelligence import assess


def project(records, sources, profiles, cfg, day):
    by_id=defaultdict(list)
    for s in sources:
        by_id[s["id"]].append(s)
    result=[]
    peers=defaultdict(list)
    for row in records:
        refs=by_id[row["id"]]
        profile=profiles.get(row["snapshot_domain"])
        p=assess(profile,cfg,day) if profile else None
        f=prospect.facts(p,cfg) if p else dict(minimum=cfg.minimum)
        def first(flag):
            return next((dict(s,ref=s["document"]) for s in refs if s.get(flag)=="1"),None)
        city=first("city_number")
        site=first("local_site_number")
        indicator=first("employee_number")
        direct=first("workplace")
        held=row["review_band"]=="Hold"
        if held:
            f.update(blocked=True,risk=row["review_basis"])
        if row["cohort"]=="New membership hold" or row["workplace"].startswith(("Outside","Speikern")):
            f.update(excluded=True)
        if "canteen" in row["lunch"].casefold() and "no internal" not in row["lunch"].casefold():
            f["incumbent"]=True
        if not p and row["industry"] not in ("","Unknown") and refs and not held:
            f.update(industry=dict(refs[0],ref=refs[0]["document"]),sector_clue=True)
        if city and not site and not held:
            f.update(city_clue=True)
        if not f.get("allocated"):
            if f.get("conflict") or re.search(r"(?i)conflict|incompatible scopes| vs ",row["local_estimate"]):
                f["basis"]="Conflicting information"
            elif site:
                f["basis"]="Site indication • age or perimeter unresolved"
            elif city:
                f["basis"]="City-level workforce"
            elif first("capacity_or_FTE"):
                f["basis"]="Local FTE" if "FTE" in row["scale"] else "Site capacity"
            elif indicator and f.get("basis",prospect.UNKNOWN)==prospect.UNKNOWN:
                f["basis"]="Directory indication" if "directory" in row["scale"].lower() else "Company-wide workforce"
        # A reviewed number can prioritize a size check. It cannot certify an address.
        if f.get("incumbent"):
            f["risk"]="Existing provision • verify any gap before spending"
        if not f.get("local") and not held:
            f["risk"]="Verify site allocation and legal operator" if city or direct else "Operating workplace unverified"
        if f.get("local"):
            peers[f["address"]["postcode"]].append((row["id"],f["address"]))
        missing=list(p["missing"]) if p else ["employer","workplace","site minimum","lunch gap","relevant buyer"]
        urls=list(dict.fromkeys([s["url"] for s in refs]+[c["url"] for c in profile["document"]["claims"]
                  if c.get("status")=="supported" and c.get("decision") not in ("reject","flag")])) if profile else list(dict.fromkeys(s["url"] for s in refs))
        result.append(dict(id=row["id"],name=row["employer"],domain=row["domain"],original=row["original"],
            cohort=row["cohort"],previous=row["current_score"],old_tier=row["current_tier"],
            prior_priority=row["review_band"],workplace=row["workplace"],industry=row["industry"],lunch=row["lunch"],
            scale=row["local_estimate"] if row["local_estimate"]!="Unknown" else row["scale"],
            city_indicator=bool(city and not site),historical=bool(f.get("basis")=="Historical site observation"),
            buyer=p["buyer"].get("value") if p else None,missing=missing,completeness=p["completeness"] if p else None,
            eligible=bool(p and p["eligible"]),facts=f,urls=urls,reference_day=str(day),next=row["next"]))
    if len({r["id"] for r in result})!=len(result):
        raise ValueError("Duplicate register key")
    for r in result:
        f=r.pop("facts")
        if f.get("local"):
            address=f["address"]
            group=peers[address["postcode"]]
            others=[a for i,a in group if i!=r["id"]]
            if others:
                peer=min(others,key=lambda a:(a["value"].casefold()!=address["value"].casefold(),a["ref"]))
                f.update(peer=peer,same_address=peer["value"].casefold()==address["value"].casefold())
        r["prospect"]=prospect.evaluate(f,cfg.prospect_weights)
        r["priority"]=r["prospect"]["priority"]
        if r["priority"]:
            r["prospect"]["questions"]["verification"]=r["next"]
    return sorted(result,key=lambda r:(not r["priority"],not r["prospect"]["stages"]["potential"],
        -r["prospect"]["score"],not r["historical"],r["name"].casefold()))


def export(records):
    output=io.StringIO(newline="")
    writer=csv.writer(output,quoting=csv.QUOTE_ALL)
    fields="id name domain cohort original previous old_tier prior_priority reference_day workplace industry scale city_indicator historical lunch buyer eligible completeness priority next".split()
    attributes="version score basis confidence risk strongest question incumbent hold service".split()
    writer.writerow([*fields,*attributes,*prospect.STAGES,*("score_"+k for k in prospect.WEIGHTS),"missing","evidence","sources","sales_questions"])
    for r in records:
        p=r["prospect"]
        details=" | ".join(f"{k} {c['points']}/{c['cap']} {c['reason']} "+
            " ".join(x["url"] for x in c["references"]) for k,c in p["components"].items())
        writer.writerow(safe(v) for v in [*(r[k] for k in fields),*(p[k] for k in attributes),
            *(p["stages"][k] for k in prospect.STAGES),*(p["components"][k]["points"] for k in prospect.WEIGHTS),
            ", ".join(r["missing"]),details," | ".join(r["urls"])," | ".join(p["questions"].values())])
    return output.getvalue().encode("utf-8-sig")
