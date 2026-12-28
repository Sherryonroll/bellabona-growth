"""Classify and deduplicate references without following links."""
from datetime import date
from difflib import SequenceMatcher
from hashlib import sha256
import re
from urllib.parse import urlsplit, parse_qsl, urlencode

PARAMS={"id","job","jobid","job_id","job-id","jobnumber","vacancy","position","location",
        "locationid","office","city","lang","language","page","standort","region","listing","stelle","stellenid","reqid"}
TRACK={"gclid","fbclid","msclkid","ref","source","campaign","tracking"}
PATH=re.compile(r"https://[A-Za-z0-9.-]+(?:/[\w./~%-]*)?")
NOISE=re.compile(r"(?i)/referenz|/case-stud|/projekte?/|/kunden/|/portfolio/|/privacy|/datenschutz|/agbs?\b|/tag/|/ratgeber|/glossar|/fachwoerter|/find-translation|/whitepaper|/wp-content/uploads/20(?:1\d|2[0-3])/|/5-tipps|/blog/(?!.*(?:umzug-|standort|karriere|team|unternehmen|office|eröffnung))|/(?:en|de)/(?:p|c)/|/leistungen/|/loesungen/|/wettbewerb|/company/|/berufsfelder/|/professional-fields/")
STAFF=r"\d[\d.,]*\s+(?:mitarbeit\w*|beschäftigte\w*|menschen|kolleg\w*|employees|people|personen)|belegschaft"
EVENT=r"umzug|umgezogen|eröffnet|neue.{0,12}büro|verlegt|expan|relocat|opening|opened|neue arbeitsplätze|zieht um|mietet"
ROLES=r"personalleit|people (?:and|&) culture|employee experience|HR (?:director|manager)|procurement|head of people|standortleit|büroleit|workplace manager|office manager|personalreferent|leitung personal|facility manage|einkaufsleit|HR business partner|talent acquisition|geschäftsführ|managing director"
MEALS=r"kantine|betriebsrestaurant|mitarbeiterrestaurant|essenszuschuss|essensgutschein|canteen|betriebskasino|lunch subsidy|meal voucher"


def canonical(url):
    if not isinstance(url,str) or len(url)>720 or re.search(r"[\x00-\x20\\]",url):
        return ""
    base=url.split("#",1)[0].split("?",1)[0]
    if not PATH.fullmatch(base) or re.search(r"(?i)%(?:2f|5c|0a|0d|00)|/\.\.(?:/|$)",base):
        return ""
    from .provider import destination
    if not destination(base):
        return ""
    keep=[]
    for k,v in parse_qsl(urlsplit(url).query,keep_blank_values=True):
        if k.lower() in TRACK or k.lower().startswith("utm_"):
            continue
        if k.lower() not in PARAMS or not re.fullmatch(r"[\w .~-]{1,70}",v):
            return ""
        keep.append((k,v))
    value=base.replace(urlsplit(base).netloc,urlsplit(base).netloc.lower(),1)
    value+=("?"+urlencode(sorted(keep))) if keep else ""
    return value if len(value)<=420 else ""


def root(url):
    from .provider import destination
    return ".".join(destination(url).split(".")[-2:])


def assess(row,profile,cfg):
    from .discovery import geography,norm,cities
    from .evidence import HOSTILE
    url=canonical(row["url"])
    text=row["title"]+" "+row["text"]
    path=urlsplit(url).path.lower()
    own=root(url)==profile["id"]
    city=geography(text,cfg)
    local=city=="city" or any(norm(c) in norm(path) for c in cities(cfg.city))
    publication=row.get("published")
    age=None
    try:
        age=(date.fromisoformat(row["retrieved"][:10])-date.fromisoformat(publication[:10])).days
    except (ValueError,TypeError):
        pass
    kind="generic"
    if cfg.commercial and re.search(r"(?i)umwelterkl(?:ä|ae)rung|nachhaltigkeitsbericht|sustainability.report",path+" "+row["title"]):
        kind="report"
    for label,pat in (("job",r"/jobs?(?:/|$| )|stellenangebot|vacanc|/offenestellen"),
            ("benefits",r"benefits|zusatzleistung"),("office",r"standort|location|branches|offices|niederlassung"),
            ("identity",r"impressum|imprint|/team|/about|/management|/kontakt|/leadership|/unternehmen"),
            ("announcement",r"news|presse|umzug|relocation|eröffnung"),
            ("careers",r"karriere|career"),("report",r"geschäftsbericht|geschaeftsbericht|annual-report")):
        if re.search(pat,path+" "+row["title"],re.I):
            kind=label
            break
    cues=[field for field,pattern in (("local",STAFF),("buyer",ROLES),("lunch",MEALS),("move",EVENT))
          if re.search(pattern,text,re.I)]
    reason=""
    if not url or HOSTILE.search(text):
        reason="Unsafe or quarantined"
    elif NOISE.search(path) or re.search(r"(?i)ausfüllhilfe|antragsstellung|praxisleitfaden|zertifikat|/knowledge/|/budgettarife",path):
        reason="Client, policy, supplier or unrelated reference"
    elif not own and not row.get("resolved_subject"):
        reason="Publisher lead only. Resolve employer first"
    elif city=="outside" or (kind=="office" and not local):
        reason="Different or unresolved branch"
    elif age is not None and (age<0 or (kind=="job" and age>cfg.hiring_days) or
                              (kind=="announcement" and age>cfg.move_days)):
        reason="Outside freshness window"
    elif kind=="generic" and not (local and cues and path.strip("/")):
        reason="No specific business evidence"
    elif kind=="job" and not local and "lunch" not in cues:
        reason="No target-site job evidence"
    elif kind=="announcement" and not local and "buyer" not in cues:
        reason="Announcement without employer-site clue"
    language="de" if re.search(r"(?i)\b(?:und|der|wir|mit|für|unsere|am|die|standort)\b",text) else (
        "en" if re.search(r"(?i)\b(the|and|employees|our|for|office)\b",text) else "unknown")
    weight=3*local+2*own+2*(kind!="generic")+len(cues)+2*("local" in cues or "lunch" in cues)
    return dict(url=url or "",kind=kind,language=language,own=own,location=city,age_days=age,
                publication=publication,cues=cues,weight=weight,reason=reason)


def select(rows,profile,cfg,limit=5):
    """Select a bounded batch. Keep evidence of every selection and rejection."""
    audit=[]
    known={canonical(r["url"]) for r in rows if r["source"]=="extract"}
    ranked=[(assess(r,profile,cfg),r) for r in rows if r["source"]=="search"]
    chosen=[]
    texts=[]
    vacancies=set()
    for item,row in sorted(ranked,key=lambda pair:-pair[0]["weight"]):
        audit.append(item)
        url=item["url"]
        if item["reason"]:
            continue
        body=" ".join(row["text"].lower().split())
        fp=sha256(body.encode()).hexdigest()[:16]
        item["fingerprint"]=fp
        # A stable vacancy or branch identifier must survive boilerplate overlap.
        stable=bool(urlsplit(url).query or item["kind"] in ("job","office"))
        parts=urlsplit(url)
        keys=dict(parse_qsl(parts.query))
        post=next((keys[k] for k in ("jobid","job_id","job-id","job","reqid","vacancy","id") if k in keys),None)
        vacancy=(parts.hostname,post,parts.query,fp) if item["kind"]=="job" and post and body else None
        if vacancy and vacancy in vacancies:
            item["reason"]="Repeated job number and passage"
        elif url in known:
            item["reason"]="Repeated or previously extracted URL"
        elif not stable and len(body)>95 and any(
                old==body or (kind==item["kind"] and abs(len(old)-len(body))<40 and
                SequenceMatcher(None,body,old).ratio()>.94) for kind,old in texts):
            item["reason"]="Repeated or near-identical passage"
        elif len(chosen)>=limit:
            item["reason"]="Batch priority limit"
        else:
            if vacancy:
                vacancies.add(vacancy)
            chosen.append(url)
            known.add(url)
            texts.append((item["kind"],body))
            item["selected"]=True
    return chosen,audit
