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


def inventory(publication,db,ws,city):
    from tools.discovery951 import path,binding,load
    batches=[]
    for o in db.get("orders",[]):
        if (o.get("workspace")!=ws or not o.get("authorize") or o["profile"]["practice"]
                or o["profile"]["city"]!=city or not o.get("municipality")):continue
        if not path(o).exists():continue
        job=load(path(o))
        if (job["binding"]!=binding(o) or job.get("token")!=o["authorize"]["seal"]
                or job.get("state") not in ("Completed","Stopped","Failed","Running")):continue
        batches.append((o["id"],o["at"],job.get("evidence",[])))
    return combine(publication,batches,city) if batches else publication

