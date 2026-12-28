"""One extraction path for the commercial worker and retained review."""
from pydantic import ValidationError

from . import attribution, blocks, extraction


def extract(profile,rows,cfg,provider=None,limit=8,cache=None):
    selected=blocks.select(profile,rows,cfg,limit)
    decisions=[]
    calls=[]
    for block in selected:
        row=rows[block["index"]]
        for fact in attribution.suggestions(block,cfg):
            decisions.append(dict(attribution.validate(fact,block,row,profile,cfg),method="Python"))
        if provider is None:
            continue
        call=extraction.infer(provider,block,cache)
        calls.append(call)
        if call["status"]!="ok":
            continue
        try:
            batch=extraction.Batch.model_validate({"claims":call["raw"]})
        except ValidationError:
            call.update(status="invalid",reason="Outside structured contract")
            continue
        for fact in batch.claims:
            decisions.append(dict(attribution.validate(fact,block,row,profile,cfg),method=provider.identifier))
    for c in decisions:
        if c["outcome"]=="ACCEPTED" and c["field"] in ("address","frequency","company_staff"):
            key=c.get("workplace") or c["value"]
            if any(x["field"]==c["field"] and x["outcome"]!="REJECTED" and
                   (x.get("workplace") or x["value"])!=key for x in decisions):
                c.update(outcome="REVIEW REQUIRED",reason="Separate workplaces or competing observations")
    return dict(blocks=selected,calls=calls,decisions=decisions,
                model=provider.identifier if provider else None,
                fallback=any(c["status"]!="ok" for c in calls))


def merge(doc, audit):
    doc["extraction"]=audit
    for c in audit["decisions"]:
        if c["outcome"]!="ACCEPTED":
            continue
        field=c["field"]
        exists=any(x["field"]==field and (x["value"]==c["value"] or
            field=="address" and blocks.address_key(x["street"],x["postcode"])==c["workplace"])
            for x in doc["claims"])
        if exists:
            continue
        fact=dict(c,span=c["original"],excerpt=c["quote"],source="extract",status="supported",
                  independent=True,title=c["source_type"],ai_added=c["method"]!="Python")
        if field=="buyer":
            direct=c["department"] in ("HR","Administration","Workplace","Procurement")
            fact.update(strong=True,current_role=True,direct=direct,relevant=direct,identity_supported=True)
        doc["claims"].append(fact)
    doc["ai_added"]=sum(bool(c.get("ai_added")) for c in doc["claims"])
    return doc
