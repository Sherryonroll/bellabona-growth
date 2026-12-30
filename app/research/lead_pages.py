"""Field-specific priorities and a content-aware, per-record evidence index."""
from collections import defaultdict
from hashlib import sha256
import re
from urllib.parse import unquote, urlsplit

from .evidence import HOSTILE
from .provider import destination
from .sources import canonical

NOISE=re.compile(r"(?i)datenschutz|privacy|cookies?|terms.and.conditions|allgemeine geschäftsbedingungen|"
                 r"\bagb\b|preisliste|rate.?card|mediadaten|price.?list|produktkatalog|product.catalog|"
                 r"anlieferbedingungen|supplier.(?:guide|terms)|lieferbedingungen|\bidv\b|/pricing\b")
FIELDS={
    "workforce":r"mitarbeit|beschäftigt|employees|headcount|workforce|geschäftsbericht|annual.report|umwelt|environmental|belegschaft|standortbericht|arbeitgeberprofil",
    "canteen":r"mittagessen|kantine|canteen|food service|mittagspause|subsidy|essens|meal |betriebsrestaurant|kitchen|verpflegung|lunch|cafeteria|staff restaurant|catering|benefit",
    "buyer":r"management|leadership|team\b|ansprechpartner|geschäftsführ|leiter|standortleitung|office.manager|people.and.culture|personal(?:leitung|leiter)|facilit|head.of|einkaufsleit|procurement|finanzleit",
    "timing":r"presse|news|eröffn|erweiter|expansion|umzug|relocation|recruit|vacanc|stellung|stelle\b|jobs?/|jetzt bewerben|we are hiring|apply now",
    "attendance":r"präsenztage|vor ort|on.site|anwesenheit|office days|arbeitsmodell|schichtbetrieb|hybrid",
    "address":r"standort|location|kontakt|contact|anfahrt|impressum|anschrift|address|imprint",
    "website":r"impressum|imprint|legal.notice|unternehmen|über.uns|about.us",
    "industry":r"unternehmen|über.uns|products|company|leistungen|services|fertigung|profile",
}
RELATED={
    "workforce":r"standort|about.us|unternehmen|locations|company|regional|firmenprofil|nachhaltigkeit|sustainability",
    "canteen":r"karriere|career|vorteile|arbeiten.bei|workplace|office|employee|arbeiten|facilities|umwelt|nachhaltig|environmental",
    "buyer":r"impressum|kontakt|contact|leitung|führung|officers|imprint|unternehmen|about.us",
    "timing":r"career|karriere|benefit|personal|stellenangebote|office|mitteilung",
}


def fingerprint(page):
    return sha256(" ".join(page.get("text","").split()).encode()).hexdigest()


def edition(page):
    meta=" ".join(str(page.get(k) or "") for k in ("edition","title","url"))
    return next(iter(re.findall(r"(?<!\d)20\d\d(?!\d)",meta)),"")


def freshness(old,new):
    if not old:
        return "New URL"
    from .lead_facts import iso
    observed=iso(new.get("retrieved"))
    if observed and all((d:=iso(v.get("retrieved"))) and (observed-d).days>365 for v in old):
        return "Expired capture"
    if any(fingerprint(p)==fingerprint(new) and
           (edition(p),p.get("period"),p.get("published"))==(edition(new),new.get("period"),new.get("published")) for p in old):
        return "Same content"
    p=old[-1]
    if new.get("period") and new["period"]!=p.get("period"):
        return "Different reporting period"
    if edition(new) and edition(new)!=edition(p):
        return "Different edition"
    if new.get("published") and new["published"]>str(p.get("published") or ""):
        return "Newer publication"
    if any(r.get("partial") or r.get("truncated") or "[…]" in r.get("text","") or "…]" in r.get("text","") for r in old):
        return "Partial prior capture"
    snippet=" ".join(new["text"].casefold().split())
    if snippet and any(snippet in " ".join(x["text"].casefold().split()) for x in old):
        return "Passage already retained"
    return "New passage" if new["source"]=="search" else "Changed content"


def assess(page,missing,city=""):
    uri=unquote(urlsplit(page["url"]).path)
    head=uri.replace("-"," ")+" "+page.get("title","")
    text=page.get("text","")
    if not destination(page["url"]) or HOSTILE.search(text+" "+head):
        return 0,[],"Unsafe source"
    if NOISE.search(uri+" "+head) and not re.search(r"(?i)impressum|imprint",head):
        return 0,[],"Non-research page"
    scores={}
    for k in missing:
        if k not in FIELDS:
            continue
        direct=bool(re.search(FIELDS[k],head,re.I))
        relevant=bool(re.search(FIELDS[k],text,re.I))
        indirect=bool(k in RELATED and re.search(RELATED[k],head,re.I))
        value=6*direct+4*relevant+2*indirect
        if k=="timing" and value and (page.get("published") or re.search(r"\b20\d\d\b",text)):
            value+=3
        if k=="workforce" and value and re.search(r"(?i)\d[\d.,]*\s*(?:mitarbei|beschäftigt|angestellt|employees|people)",text):
            value+=4
        if value:
            scores[k]=value
    if not scores:
        return 0,[],"No link to the current gaps"
    relevance=sum(scores.values())+2*(len(scores)-1)+int(bool(city and city.casefold() in text.casefold()))
    fields=sorted(scores,key=scores.get,reverse=True)
    return relevance,fields,"Relevant to "+", ".join(fields)


def rank(pages,gaps,city,attempted=()):
    """Keep distinct passages. One candidate per URL, and never retry an exhausted batch."""
    old=defaultdict(list)
    for p in pages:
        if p["source"]=="extract":
            old[p["url"]].append(p)
    by_url={}
    for p in pages:
        if p["source"]!="search":
            continue
        url=p["url"]
        score,fields,why=assess(p,gaps,city)
        prior=old[url]
        status=freshness(prior,p)
        if url in attempted:
            score,why=0,"Already attempted this pass"
        elif status in ("Same content","Passage already retained"):
            score,why=0,"Already captured"
        elif prior and score:
            # Snippets often truncate a longer passage. Only new field-bearing context warrants another read.
            tokens=lambda s:set(re.findall(r"[\w]{3,}",s.casefold()))
            novel=tokens(p["text"])-tokens(" ".join(x["text"] for x in prior))
            if status not in ("Expired capture","Newer publication","Different edition","Different reporting period") and (
                len(novel)<3 or not any(re.search(FIELDS[f],p["text"],re.I) for f in fields)):
                score,why=0,"Retained context sufficient"
        choice=dict(url=url,score=score,fields=fields,reason=why,cache=status,hash=fingerprint(p),
                    edition=edition(p),period=p.get("period"),published=p.get("published"),selected=False)
        if url not in by_url or score>by_url[url]["score"]:
            by_url[url]=choice
    return sorted(by_url.values(),key=lambda x:(-x["score"],x["url"]))


def diagnostics(urls,data):
    """Match only observed identifiers. Never guess which submitted URL a redirect came from."""
    hits=defaultdict(list)
    failed=set()
    for entry in (data.get("failed_results") or []):
        if isinstance(entry,dict) and isinstance(entry.get("url"),str):
            failed.add(entry["url"])
    for item in data.get("results",[]):
        if not isinstance(item,dict) or not isinstance(item.get("url"),str):
            continue
        key=item.get("original_url") or item.get("requested_url") or item["url"]
        if not isinstance(key,str):
            continue
        if key not in urls:
            key=next((v for v in urls if canonical(v)==canonical(key) and canonical(key)),key)
        hits[key].append(item)
    seen=set()
    results=[]
    for url in urls:
        items=hits[url]
        state="Missing provider result"
        if not destination(url):
            state="Safety rejection"
        elif url in failed:
            state="Provider extraction failure"
        elif len(items)>1:
            state="Unknown"
        elif items:
            item=items[0]
            text=item.get("raw_content","")
            if not destination(canonical(item["url"])):
                state="Safety rejection"
            elif not isinstance(text,str):
                state="Parsing failure"
            elif item.get("unsupported") is True:
                state="Unsupported document"
            elif not text.strip():
                state="Empty content"
            elif HOSTILE.search(text):
                state="Safety rejection"
            elif fingerprint({"text":text}) in seen:
                state="Duplicate content"
            elif item["url"]!=url and canonical(item["url"])!=canonical(url):
                state="Redirect"
            elif canonical(item["url"])!=item["url"] or item["url"]!=url:
                state="Canonical URL change"
            else:
                state="Captured"
            if isinstance(text,str):
                seen.add(fingerprint({"text":text}))
        results.append(dict(url=url,reason=state))
    return results
