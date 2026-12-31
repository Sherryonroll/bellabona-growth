"""Rebuild operational leads from authorized, encrypted order checkpoints.
Original publication rows and historical message versions are never rewritten.
"""
import re
import unicodedata

from app.campaign import ALIASES
from app.research import lead_facts
from app.research.subjects import key as employer
from tools.targeting import key


def address(row):
    field=row["fields"].get("address",{})
    if field.get("status")!="Verified" or not row.get("local"):return ""
    text=unicodedata.normalize("NFC",field["value"]).casefold().replace("strasse","str")
    for canonical,names in ALIASES.items():
        for alias in names:
            text=re.sub(r"\b"+re.escape(alias.casefold())+r"\s*$",canonical.casefold(),text)
    return re.sub(r"[^\w]","",text)


def workplace(row):
    return employer(row["company"]),address(row)


def combine(publication,batches,city):
    rows=list(publication)
    index={}
    domains={}
    for i,r in enumerate(rows):
        name,place=workplace(r)
        if place:
            index[name,place]=i
            domains[str(r["id"]),place]=i
    for run,when,entries in batches:
        for record in entries:
            name,place=workplace(record)
            if not name or not place:continue
            domain=str(record["id"])
            i=index.get((name,place),domains.get((domain,place)))
            row=dict(record)
            history=[]
            if i is not None:
                old=rows[i]
                history=list(old.get("observations952",[]))
                if not history:history.append(dict(run="Publication",at=old["as_of"],fields=old["fields"]))
                # Do not replace reviewed facts, exclusion flags or original rank with a search hit.
                fields=dict(old["fields"])
                for k,v in record["fields"].items():
                    prev=fields.get(k,{})
                    if k=="address" or prev.get("status")=="Conflicting":continue
                    if v.get("status") in lead_facts.VALID:
                        if prev.get("status") not in lead_facts.VALID:fields[k]=v
                        elif v["value"]!=prev["value"]:fields[k]=dict(prev,status="Conflicting")
                row=dict(old,fields=fields,missing=[k for k in old["missing"] if fields.get(k,{}).get("status") not in lead_facts.VALID])
            else:
                i=len(rows)
                rows.append(None)
                row["id"]="site-"+key([city,name,place])[:24]
            history.append(dict(run=run,at=when,fields=record["fields"]))
            row.update(observations952=history,workplace_id=key([city,name,place]),run952=run,
                       observation_digest=key(history))
            rows[i]=row
            index[name,place]=domains[domain,place]=i
    return rows


def checkpoints(db,ws,city):
    from tools.discovery951 import path,binding,load
    for o in db.get("orders",[]):
        if (o.get("workspace")!=ws or not o.get("authorize") or o["profile"]["practice"]
                or o["profile"]["city"]!=city or not o.get("municipality")):continue
        if not path(o).exists():continue
        job=load(path(o))
        if (job["binding"]!=binding(o) or job.get("token")!=o["authorize"]["seal"]
                or job.get("state") not in ("Completed","Stopped","Failed","Running")):continue
        yield o,job


def inventory(publication,db,ws,city):
    batches=[]
    for o,job in checkpoints(db,ws,city):
        batches.append((o["id"],o["at"],job.get("evidence",[])))
        for review in db.get("workplaceReviews",{}).values():
            if review["order"]==o["id"] and review["binding"]==job["binding"]:
                batches.append((o["id"],review["at"],[review["row"]]))
    return combine(publication,batches,city) if batches else publication


def queue(db,ws,city,saved):
    """Project only named, unresolved employers from sealed orders in this market."""
    from app.research.provider import destination
    from tools.employer_discovery import page_priority
    existing={employer(row["company"]) for row in saved}
    sites={destination(row["fields"].get("website",{}).get("value","")) for row in saved}
    found={}
    for o,job in checkpoints(db,ws,city):
        results={employer(r["company"]):r for r in job.get("results",[]) if r.get("company")}
        for hit in job.get("audit",[]):
            name=hit.get("company","")
            domain=hit.get("domain","")
            ref=employer(name)
            if (not ref or not domain or destination("https://"+domain+"/")!=domain
                    or ref in existing or domain in sites or hit["outcome"] in ("Verified","Duplicate","Repeated")):continue
            result=results.get(ref,{})
            record=job.get("researchRows",{}).get(domain)
            source=result.get("source") or ""
            if not lead_facts.related(destination(source),domain) or page_priority(source)==99:source=""
            identity=key([ws,city,domain,ref])
            if identity in db.get("workplaceReviews",{}):continue
            reviewed=bool(record or result or hit["outcome"]=="Rejected")
            if domain in found and found[domain]["reviewed"] and not reviewed:continue
            reason=hit["reason"] if reviewed else "Workplace review incomplete"
            if hit["outcome"]=="Deferred":reason=hit["reason"]
            fields=record["fields"] if record else {}
            retained=[k for k in lead_facts.REQUIRED if k not in ("address","website")
                      and fields.get(k,{}).get("status") in lead_facts.VALID]
            found[domain]=dict(id=identity,company=name,domain=domain,source=source,
                order=o["id"],binding=job["binding"],reason=reason,reviewed=reviewed,
                checked=o["at"][:10],retained=retained,
                missing=[k for k in lead_facts.REQUIRED if k not in retained and k!="website"])
    return list(found.values())


def verify_candidate(db,ws,entry,evidence,actor):
    """Manual confirmation is a new, dated observation. Never mutate the sealed job."""
    from tools import targeting as t,order95
    from tools.employer_discovery import page_priority
    from tools.discovery951 import review_result
    from app.research.lead_rank import project
    from app.research.provider import destination
    from app.research.evidence import HOSTILE
    p=db["active"]
    t.require(not p["practice"] and evidence.get("confirm") is True,"Confirm a staffed operating site.")
    city=p["city"]
    o,job=next((o,j) for o,j in checkpoints(db,ws,city) if o["id"]==entry["order"] and j["binding"]==entry["binding"])
    domain=entry["domain"]
    t.require(entry["id"]==key([ws,city,domain,employer(entry["company"])]) and
              entry["id"] not in db.get("workplaceReviews",{}),"Refresh this employer before reviewing it.")
    event=t.verify(dict(field="address",source=t.SOURCES[0],scope="Workplace",
        value=evidence["value"],reference=evidence["reference"],date=evidence["date"],
        excerpt=evidence["excerpt"],notes="",reason="Operator confirmed a staffed workplace from the official page"),p,actor,{})
    url=event["reference"]
    t.require(lead_facts.related(destination(url),domain) and page_priority(url)<99,
              "Use an official HTTPS workplace page on the listed company domain.")
    value=event["value"]
    street=value.split(",")[0].strip()
    t.require("," in value and re.fullmatch(r"(?=.*[^\W\d_])[\w .ßäöüÄÖÜ'-]{3,110}\s+\d{1,5}[a-zA-Z]?(?:[-/]\d{1,5})?",street)
              and not re.search(r"(?i)postfach|p\.?\s*o\.?\s*box|c/o|registered|virtual|virtuell",value),
              "Include street and building number, followed by a comma, postcode and city.")
    excerpt=event["excerpt"]
    t.require(not HOSTILE.search(excerpt) and not re.search(
        r"(?i)registered office only|registersitz|nur rechtssitz|no (?:local )?office|kein\w* (?:büro|standort)|former|ehemalig|virtual|postfach",excerpt)
        and re.search(r"(?i)\b(?:office|workplace|branch|standort|büro|niederlassung|werk|zentrale|headquarters|factory)\b",excerpt)
        and re.sub(r"\W","",value.casefold()) in re.sub(r"\W","",excerpt.casefold()),
        "Cite the operating workplace and complete address in your evidence. A registered seat alone is insufficient.")
    old=job.get("researchRows",{}).get(domain,{})
    t.require(not old.get("identity_conflict") and not old.get("ambiguous") and
              old.get("fields",{}).get("address",{}).get("status")!="Conflicting",
              "Conflicting identity or workplace evidence needs independent review.")
    fields={k:lead_facts.fact() for k in (*lead_facts.REQUIRED,"meals","attendance")}
    if old and employer(old["company"])==employer(entry["company"]):
        fields.update(old["fields"])
    for k,v in (("address",value),("website","https://"+domain+"/")):
        fields[k]=lead_facts.fact(v,"Verified",dict(url=url,retrieved=event["date"]),excerpt,
            scope="Workplace" if k=="address" else "Employer",method="Human review of official workplace page",confidence="High")
    cfg=order95.configuration(o,o["sectors"][0])
    row=project(dict(id=domain,name=entry["company"],origin="Manual workplace review"),
                dict(fields=fields,signals=old.get("signals",[]),observations=old.get("observations",{})),cfg)
    row.update(attended_discovery=True,geography="City")
    t.require(review_result(row,cfg,p)["accepted"],"This address does not match the authorized location.")
    db.setdefault("workplaceReviews",{})[entry["id"]]=dict(order=o["id"],binding=job["binding"],row=row,at=event["at"],evidence=event)

