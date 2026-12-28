"""Local public evidence windows. IDs bind a passage to an immutable document."""
from hashlib import sha256
import re

from .discovery import norm
from .provider import destination
from .sources import root


def digest(*parts):
    return sha256("\0".join(parts).encode()).hexdigest()[:24]


def address_key(street, postcode):
    street = re.sub(r"(?i)str(?:asse|aße|\.)?(?=\s*\d)", "str", street)
    return norm(street)+":"+postcode.removeprefix("D-")


def clean(row):
    from .evidence import HOSTILE
    return (destination(row["url"]) and row["text"] and
            not HOSTILE.search(row["title"]+" • "+row["text"]))


def resolve(name, rows):
    """Anchor a supervised target to an imprint or an exact named operator.
    A brand or group domain alone is insufficient to identify a legal entity.
    """
    stem = norm(name.split()[0])
    candidates = {}
    for page in rows:
        if page["source"] != "extract" or not clean(page):
            continue
        domain = root(page["url"])
        if len(stem)<3 or not norm(domain.split(".")[0]).startswith(stem):
            continue
        title = page["title"]
        text = title+" • "+page["text"]
        if not re.search(r"(?i)impressum|imprint|geschäftsführ|handelsregister|headquarters|kontakt",text+" "+page["url"]):
            continue
        legal = name
        if not re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",text,re.I):
            # A directory trading label can point at an operator with a different suffix.
            # Keep the association provisional until independently reviewed.
            if re.search(r"(?i)\b(?:GmbH|AG|KG|SE|e\.\s*V\.)",name):
                continue
            brand = " ".join(name.split()[:2])
            alias = re.search(re.escape(brand)+r"\s+(?:gGmbH|GmbH|AG)\b",text,re.I)
            if not alias:
                continue
            legal = alias[0]
        candidates[domain] = legal
    if len(candidates)!=1:
        return dict(id="unresolved.invalid", name=name, legal=None, ambiguous=True, seeds=[])
    domain, legal = next(iter(candidates.items()))
    return dict(id=domain,name=legal,legal=legal,alias=name,ambiguous=legal!=name,seeds=[])


def own(row, profile):
    host = destination(row["url"])
    domain = profile["id"]
    return bool(host and (host == domain or host.endswith("."+domain)))


def source_id(row):
    return digest(row["url"],row["retrieved"],row["title"],row["text"])


# Ordered by marginal value, then round-robin within each category.
ROLE = (r"Head of HR|Head of People(?: & Culture)?|HR Manager(?:in)?|Personalreferent(?:in)?|"
        r"Personal(?:leitung|leiter(?:in)?)|Betriebsleitung(?: [\w-]+){0,3}|"
        r"Geschäftsführ(?:er(?:in)?|ung)|Managing Director|Office Manager(?:in)?|"
        r"Workplace Manager|Leitung (?:Personal|Verwaltung|Facility Management)|Büroleitung|"
        r"Standortleit(?:ung|er(?:in)?)|Verwaltungsleitung|HR Business Partner")
PATTERNS = {
    "professional": ROLE,
    "lunch": r"(?:gemeinsam\w* )?(?:Mittagessen|shared lunch|team lunch|lunch together)|Kantine|canteen|Betriebsrestaurant|Essenszuschuss",
    "address": r"\b(?:D-)?\d{5}\s+[A-ZÄÖÜ][\w-]+",
    "workforce": r"\b(?:mehr als |rund |über |more than |around )?\d[\d.,]*\s+(?:Beschäftigte|Mitarbeit\w*|employees|FTE|Arbeitsplätze|desks)",
    "hiring":r"Stellenangebote?|hiring|job opening|wir suchen",
    "move":r"umgezogen|eröffnet|neues Büro|relocated|expanded|Erweiterung",
    "attendance":r"Homeoffice|hybrid|Anwesenheit|on.site",
    "benefits":r"benefits|Zuschuss|Altersvorsorge|Jobticket",
    "identity":r"Handelsregister|Impressum|Geschäftssitz|imprint|registered office",
}


def select(profile, rows, cfg, limit=8):
    if not 1 <= limit <= 24:
        raise ValueError("Block limit outside policy")
    legal = profile.get("legal") or profile["name"]
    choices = {k:[] for k in PATTERNS}
    for index,row in enumerate(rows):
        if row["source"]!="extract" or not own(row,profile) or not clean(row):
            continue
        text = row["text"]
        sid = source_id(row)
        imprint = bool(re.search(r"impressum|imprint",row["url"],re.I))
        for kind,pattern in PATTERNS.items():
            for n,m in enumerate(re.finditer(pattern,text,re.I)):
                if n>=32:
                    break
                start = max(0,m.start()-260)
                end = min(len(text),m.end()+300)
                block = text[start:end]
                priority = 2*int(legal.casefold() in block.casefold()) + int(len(text)<9000)
                if kind=="professional":
                    priority += 8*bool(re.search(r"Head of HR|HR Managerin|Personalreferentin|Betriebsleitung|Geschäftsführung:|Geschäftsführer: Herr",m[0],re.I))
                    priority += 3*imprint + 2*bool(re.search("Bewerberservice|Bewerbung|Stellenangebote|Standorte",row["title"],re.I))
                if kind=="address":
                    priority += 6*bool(re.search("kontakt|contact",row["url"],re.I)) + 5*imprint + 3*bool(re.search("Office|Kontakt|Werk Süd",block,re.I))
                if kind=="workforce":
                    priority += 4*bool(re.search("mehr als|more than",m[0],re.I))
                if kind=="lunch":
                    priority += 6*bool(re.search(r"pro Woche|weekly|a week|wöchentlich",block,re.I))
                choices[kind].append((-priority,index,start,end,sid))
    for group in choices.values():
        group.sort(reverse=True)
    selected=[]
    seen=set()
    while len(selected)<limit:
        initial=len(selected)
        for kind,group in choices.items():
            while group:
                _,index,start,end,sid = group.pop()
                row = rows[index]
                block = row["text"][start:end]
                if digest(block) in seen or any(p["source_id"]==sid and
                        min(end,p["end"])-max(start,p["start"])>min(end-start,p["end"]-p["start"])*.65 for p in selected):
                    continue
                seen.add(digest(block))
                selected.append(dict(source_id=sid,block_id=digest(sid,str(start),str(end)),index=index,
                    start=start,end=end,category=kind,text=block,title=row["title"][:120],
                    employer=legal,city=cfg.city,published=row.get("published"),retrieved=row["retrieved"][:10]))
                if len(selected)==limit:
                    return selected
                break
        if len(selected)==initial:
            break
    return selected
