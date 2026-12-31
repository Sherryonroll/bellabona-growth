"""Private, per-order triage. No page or domain is an employer by default."""
import re
from app.research import discovery, lead_facts, subjects
from app.research.evidence import HOSTILE
from app.research.provider import compact, destination
from app.research.sources import root

OFFICE=re.compile(r"(?i)\b(?:standorte?|büro|niederlassung|firmensitz|zentrale|office|branches|locations?|headquarters|werk|anfahrt|kontakt|contact|impressum)\b")
PORTAL=re.compile(r"(?i)\b(?:jobbörse|stellenangebote|stellenportal|job board|jobs in|top \d+|compare|ranking|verzeichnis|firmenverzeichnis|directory|job listings|personalvermittlung)\b")
DENY=discovery.DENY | {"jobs","xing","linkedin","facebook","glassdoor","stepstone","kununu","indeed","yelp","gelbeseiten","tripadvisor","firmendatenbank","kompass","werliefertwas","wlw","meinestadt","jameda","businessinsider","clutch","trustpilot","wordpress","blogspot","github"}


def note(profile,outcome,reason):
    for entry in profile.get("audit",[]):
        entry.update(outcome=outcome,reason=reason)
        if profile.get("name"):
            entry["company"]=profile["name"]


def page_priority(url):
    from urllib.parse import urlsplit,unquote
    path=unquote(urlsplit(url).path).lower().rstrip("/")
    if re.search(r"(?:\.(?:txt|xml|json|rss|png|jpg|gif|zip|js|css)$|/(?:llms(?:-full)?|robots|sitemap)(?:/|$))",path):
        return 99
    if re.search(r"standort|location|office|niederlassung|anfahrt|branch",path):return 0
    if re.search(r"kontakt|contact|impressum|imprint",path):return 1
    return 2 if not path or re.search(r"about|ueber-uns|über-uns",path) else 3


def lookup(cfg,profile,language):
    # A returned page can supply only a validated host, never query instructions.
    domain=profile["domain"]
    if destination("https://"+domain+"/")!=domain:raise ValueError("Invalid host")
    town=cfg.city if language else lead_facts.aliases(cfg)[-1] if not cfg.municipalities else cfg.city
    terms="office location contact" if language else "Standort Kontakt Impressum"
    return f'site:{domain} "{town}" {terms}'


def risk(row):
    text=row["title"]+" • "+row["text"]
    if HOSTILE.search(text):return "Unsafe document content"
    if set(destination(row["url"]).split(".")) & DENY:return "Directory, job board or shared host"
    # A footer link to the newsroom does not make an office page a publisher.
    kind=subjects.document_type(dict(row,text=row["text"][:400].replace("›"," ").replace("Newsroom","")))
    if kind in subjects.INTERMEDIARY or kind=="Job advertisement":
        return kind+" · employer website not established"
    if PORTAL.search(row["title"]) or lead_facts.BAD.search(text[:400]):
        return "Intermediary or client reference"
    if re.search(r"(?i)\b(?:kein\w*|ohne|no)\s+(?:eigen\w* |local )?(?:büro|office|niederlassung|standort)\b",text):
        return "Source denies a workplace"
    return ""


def identities(rows,domain):
    # Use names actually printed on the matching host. Never title-case a URL.
    legal={}
    brands={}
    stem=discovery.norm(domain.split(".")[0])
    for row in rows:
        names=discovery.legal_names(row["title"]+" • "+row["text"],domain)
        for name in names:
            if len(name)<=110 and len(stem)>=3:
                legal.setdefault(discovery.norm(name),name)
        if row["source"]=="search":
            for label in re.split(r"\s+[–—:-]\s+|[|•]",row["title"]):
                label=label.strip()
                if (len(stem)>=4 and discovery.norm(label)==stem
                        and re.fullmatch(r"[\w][\w .&+-]{2,79}",label)
                        and not OFFICE.fullmatch(label)):
                    brands.setdefault(stem,label)
    return list(legal.values()),list(brands.values())


def screen(data,cfg,job,seen):
    """Account for each returned search hit before identity or commercial checks."""
    job["searches"]+=1
    groups={}
    for pos,item in enumerate(data["results"][:12],1):
        job["rawResults"]+=1
        entry=dict(search=job["searches"],hit=pos,domain="",outcome="Rejected",reason="Unsupported or unsafe source URL")
        job["audit"].append(entry)
        if pos>10 or not isinstance(item,dict):
            entry.update(reason="Malformed or excess search result")
            continue
        batch=compact(dict(results=[item]),"search",directory=True)
        if not batch:continue
        row=batch[0]
        domain=entry["domain"]=root(row["url"])
        signature=(row["url"],row["text"])
        if signature in seen:
            job["repeatHits"]+=1
            entry.update(outcome="Repeated",reason="Same source and excerpt already screened")
            continue
        seen.add(signature)
        reason=risk(row)
        if reason:
            entry.update(reason=reason)
            continue
        text=row["title"]+" • "+row["text"]
        geo=discovery.geography(text,cfg)
        if geo=="outside":
            entry.update(reason="Location outside search area")
            continue
        local=geo in ("city","approved") or any(
            discovery.norm(town) in discovery.norm(row["url"].split("/",3)[-1])
            for town in lead_facts.aliases(cfg))
        site=bool(OFFICE.search(text+" "+row["url"]))
        if not local and not site:
            entry.update(reason="No local or workplace clue")
            continue
        group=groups.setdefault(domain,dict(id=domain,domain=domain,seeds=[],audit=[],
                                            local_hint=False,site_hint=False,ambiguous=False,origin="Tavily"))
        group["seeds"].append(row)
        group["audit"].append(entry)
        group["local_hint"]|=local
        group["site_hint"]|=site
    options=[]
    for group in groups.values():
        legal,brands=identities(group["seeds"],group["domain"])
        if len(legal)>1:
            note(group,"Rejected","Competing employer identities on one host")
            continue
        name=next(iter(legal or brands),None)
        if not name and not (group["site_hint"] and group["local_hint"]):
            note(group,"Rejected","No source-backed company name or local office page")
            continue
        group.update(name=name,legal=legal[0] if legal else None,aliases=legal or brands)
        note(group,"Pending","Awaiting workplace review" if name else "Check identity on original page")
        options.append(group)
    return sorted(options,key=lambda g:(not g["local_hint"],not g["site_hint"],not g["legal"],not g["name"]))


def confirm(profile,rows):
    """Require a matching source on the original site before a workplace can count."""
    domain=profile["domain"]
    extracts=[r for r in rows if r["source"]=="extract" and lead_facts.related(destination(r["url"]),domain)]
    if not extracts:return profile.get("source_error","No usable first-party page returned")
    legal,brands=identities(rows,domain)
    if len(legal)>1:return "Conflicting company names on the employer website"
    if legal:
        name=legal[0]
        profile.update(name=name,legal=name,aliases=legal)
    elif brands:
        name=brands[0]
        # An office page bearing another legal entity cannot confirm this brand.
        if any(discovery.LEGAL.search(r["text"]) for r in extracts):
            return "Legal entity does not match the proposed website"
    else:return "No company name linked to this website"
    pattern=r"(?<!\w)"+re.escape(name)+r"(?!\w)"
    if not any(re.search(pattern,r["text"],re.I) for r in extracts):
        return "Employer name not confirmed on first-party content"
    return ""
