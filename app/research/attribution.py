"""Independent source tests. No provider has access to a score or review decision."""
import re
from datetime import date

from . import blocks, context, observations
from .discovery import norm
from .extraction import Fact
from .evidence import STREET, local_pattern


PERSON = r"(?:Dr\. )?[A-ZÄÖÜ][a-zäöüßéè-]{1,28}(?: (?:von |van |de )?[A-ZÄÖÜ][a-zäöüßéè-]{1,30}){1,2}"
ROLE = r"(?:Gruppenleiter(?:in)? Verwaltung/Personal|"+blocks.ROLE+r")(?:\s*(?:/|und|&)\s*(?:"+blocks.ROLE+r"))?"
FORMER = r"(?i)\b(?:ehemalig\w*|former|vacant|gesucht|ausgeschieden|retired|nicht mehr|previously|früher|job opening)\b"
MEAL = r"(?i)(?:gemeinsame\w* Mittagessen|(?:shared|team) lunch(?:es)?|lunch together)"
FREQ = r"(?i)\b(?:einem|zwei|drei|vier|fünf|twice|once|two|three|four|five|[1-7])\b"
PERIOD = r"(?i)(?:pro Woche|wöchentlich|weekly|a week|per week)"
BAD_NAME = r"(?i)\b(?:Leitung|Ihre|Ihr|Ansprechperson|Portrait|Porträt|Werk|Betriebsleitung|Betriebsbüro|Bewerbung|Application|Job|Team|Bild|Office|Management|Personal|Managing|Director|Unsere|Unser|Service|Nürnberg|Kontakt|Registergericht|Karriere|Geschäftsführung|Personalabteilung|Personalleitung|Human|Stellen|Sitz|Unternehmen|Deutschland|Recruiting|Mitarbeiter|Informationen|Administration)\b"


def cards(text):
    """Preserve each roster's heading and exact original text."""
    seen=set()
    for m in re.finditer(r"(?:^|[•|\n])\s*(?:Herr |Frau )?("+PERSON+r")\s*(?:[•|,]|\()\s*("+ROLE+r")(?=\s*(?:\)|[•|\n]|$))",text):
        yield m[1],m[2],m[0].strip(" •\n|")
        seen.add((m[1],m[2]))
    for m in re.finditer(r"(?:^|[•|\n])\s*("+ROLE+r")\s*:?\s*(?:[•|]\s*|:\s*)"
                         r"((?:(?:Herr |Frau )?"+PERSON+r"(?=\s*(?:[•|,\n]|$))(?:\s*[•|,]\s*|$)){1,5})",text):
        if ":" not in m[0] and m[0].strip().startswith("•"):
            prefix=text[max(0,m.start()-80):m.start()].split("•")[-1].strip()
            if re.fullmatch(PERSON,prefix) and not re.search(BAD_NAME,prefix):
                continue
        for part in re.split("[•|,]",m[2]):
            name=re.sub(r"^(?:Herr|Frau) ","",part.strip())
            if re.search(BAD_NAME,name):
                break
            if not name or (name,m[1]) in seen:
                continue
            seen.add((name,m[1]))
            yield name,m[1],m[0].strip(" •\n|")[:440]
    for m in re.finditer(r"(?:^|[•|,]\s*)(?:Herr |Frau )?("+PERSON+r")\s*\(("+ROLE+r")\)",text):
        if (m[1],m[2]) not in seen:
            yield m[1],m[2],m[0].strip(" ,•|")


def suggestions(block, cfg):
    text=block["text"]
    for name,role,quote in cards(text):
        if name in quote and role in quote and not re.search(BAD_NAME,name):
            yield Fact(field="buyer",value=name,role=role,quote=quote,scope="company")
    pattern=r"("+STREET+r"|[A-ZÄÖÜ][\w-]+ Str\. \d+[a-z]?)[ ,•|–-]{1,12}(?:D-)?\d{5}\s+(?:"+local_pattern(cfg,text)+")"
    for m in re.finditer(pattern,text,re.I):
        yield Fact(field="address",value=m[0],quote=m[0],scope="site")
    for clause in re.split(r"[•|\n]|(?<=\.)\s+",text):
        line=clause.strip()
        if len(line)>440:
            continue
        if re.search(MEAL,line) and re.search(PERIOD,line) and re.search(FREQ,line):
            yield Fact(field="frequency",value=line,quote=line,scope="company")
        for m in re.finditer(r"(?i)\b(?:mehr als |rund |über |more than |around )?\d{1,5}\s+(?:Mitarbeitende|Mitarbeiter|Beschäftigte|employees)\b",line):
            yield Fact(field="company_staff",value=m[0],quote=line,scope="company")


def validate(f, block, row, profile, cfg):
    """Validate raw observations, then normalize. Never infer a decision right."""
    v,q=f.value,f.quote
    employer=profile.get("legal") or profile["name"]
    field=f.field
    sid=blocks.source_id(row)
    result=dict(field=field,value=v,original=v,quote=q,scope=f.scope,role=f.role,
                employer=employer,relationship="operator",workplace=None,unit=None,date=f.date,
                source_id=sid,block_id=block["block_id"],retrieved=row["retrieved"],
                published=row.get("published"),url=row["url"],acquisition=row.get("provenance",row["source"]),
                source_type="careers" if re.search("jobs|karriere|career|bewerb",row["url"],re.I) else "corporate",
                uncertain=f.uncertain,classification="Public evidence",authority="Unconfirmed")
    def finish(state,reason):
        return dict(result,outcome=state,reason=reason,
                    ref=blocks.digest(sid,field,v,f.role,q)[:16])
    def reject(why):
        return finish("REJECTED",why)
    if (sid!=block["source_id"] or blocks.digest(sid,str(block["start"]),str(block["end"]))!=block["block_id"]
            or row["text"][block["start"]:block["end"]]!=block["text"] or not blocks.clean(row)
            or not blocks.own(row,profile) or employer!=block["employer"] or row["source"]!="extract"):
        return reject("Source or employer mismatch")
    if q not in block["text"] or v not in q or not v.strip() or f.role and f.role not in q:
        return reject("Missing exact quotation or value")
    if field=="employer" and norm(v)!=norm(employer):
        return reject("Named employer differs from the target")
    if field!="buyer" and f.role:
        return reject("Unexpected role for this field")
    if f.date:
        try:
            if f.date not in q or date.fromisoformat(f.date)>date.fromisoformat(row["retrieved"][:10]):
                return reject("Unsupported date")
        except ValueError:
            return reject("Invalid date")
    idx=block["start"]+block["text"].index(q)
    before=row["text"][max(0,idx-165):idx]
    after=row["text"][idx+len(q):idx+len(q)+95]
    window=before+q+after
    bound=employer.casefold() in (window+" "+row["title"]).casefold()
    shared=bool(re.search(r"gruppe|group",row["title"]+" "+profile["id"],re.I))
    names=re.findall(r"([^•|,\n]{2,75}\b(?:GmbH|AG|SE|KG))\s*(?=[•|,\n]|$)",before+q,re.I)
    if names and not norm(names[-1]).endswith(norm(employer)) and norm(employer) not in norm(q):
        return reject("Adjacent entity differs")
    if shared and not bound:
        return reject("Group page without operator evidence")
    if re.search(FORMER,before[-45:]+q) or re.search(r"(?i)\b(?:not|kein\w*|nicht|never|geplant|planned|former|Kunde[n]?|clients?)\b",q):
        return reject("Negation, third party or outdated wording")
    reason=""
    if field=="buyer":
        if (not re.fullmatch(PERSON,v) or re.search(BAD_NAME,v) or v.startswith(("Herr ","Frau "))
                or not f.role or not re.fullmatch(ROLE+"|"+context.ROLE,f.role)):
            return reject("Unsupported name or role")
        role,name=re.escape(f.role),re.escape(v)
        linked=(re.search(name+r"\s*(?:[•|,(–-]|ist|is|heads|leitet)\s*"+role+r"\b",q) or
                re.search(role+r"\s*:?\s*(?:[•|]\s*)?(?:(?:Herr |Frau )?"+PERSON+r"\s*[•|,]\s*){0,4}(?:Herr |Frau )?"+name+r"\b",q))
        if not linked or re.search(r"(?i)gesucht|former|vacant|ehemalig|nicht mehr",after[:30]):
            return reject("Name and role are not associated")
        if (re.search(r"Geschäftsführ|Managing Director",f.role) and q.endswith(f.role)
                and re.match(r"\s*•\s*[^•]+\s*•\s*(?:…|\.\.\.)",after)):
            return reject("Organization follows role on a multi-operator roster")
        if f.scope!="company":
            reason="Verify role scope independently"
        if re.search(r"(?i)Betriebsleitung",f.role):
            reason="Check branch assignment"
        if not bound and (re.search("Geschäftsführ|Managing Director",f.role)
                          or not re.search(re.escape(profile["id"].split(".")[0]),row["title"]+" "+window,re.I)):
            reason="Confirm employer of this role"
        result.update(person=v,department=observations.department(f.role),value=v+" · "+f.role)
    elif field=="address":
        city=local_pattern(cfg,v)
        m=re.fullmatch(r"(.+?\d[a-z]?)[ ,•|–-]{1,12}(?:D-)?(\d{5})\s+("+city+")",v,re.I)
        if not m or not re.search(r"(?i)(?:str\.|straße|strasse|weg|platz|park|allee|ring|gasse|damm|hof|markt)\s*\d",m[1]) or f.scope!="site":
            return reject("Incomplete or out-of-area address")
        result.update(street=m[1],postcode=m[2],city=m[3],workplace=blocks.address_key(m[1],m[2]),
                      value=f"{m[1]}, {m[2]} {m[3]}")
        if not bound:
            reason="Confirm employer at this address"
    elif field=="frequency":
        match=re.search(FREQ,q)
        if not (match and re.search(PERIOD,q) and re.search(MEAL,q) and re.search(MEAL,v) and re.search(FREQ,v) and
                len(re.findall(FREQ,q))==1 and f.scope=="company"):
            return reject("A shared meal and explicit weekly rate are required")
        unit=match[0].lower()
        count=next((i for i,words in enumerate(["","ein einem once","zwei twice two","drei three","vier four","fünf five"])
                    if unit in words.split()),None)
        if not count and not unit.isdecimal():
            return reject("Unknown weekly rate")
        if any(n not in match[0] for n in re.findall(r"\d+",v)):
            return reject("Unrelated numerical value")
        result.update(frequency=count or int(unit),unit="per week",value=f"Shared lunch · {count or int(unit)} per week")
    elif field in ("local","company_staff","group_staff","capacity","fte"):
        pattern={"capacity":"Arbeitsplätze|desks|seats","fte":"FTE|Vollzeitäquivalente"}.get(
            field,r"Mitarbeiter\w*|Mitarbeitende\w*|Beschäftigte\w*|employees")
        if not re.search(r"(?i)\b\d[\d.,]*\s+(?:"+pattern+r")\b",v) or len(re.findall(r"\d[\d.,]*",v))!=1:
            return reject("Count or measurement unit unsupported")
        result.update(unit=field if field in ("capacity","fte") else "employees")
        if re.search(r"\b(?:19|20)\d\d\b|(?i:ausgegründet|damals|früher|vormals|historisch)",q):
            return reject("Historical or ambiguous reporting perimeter")
        if field=="company_staff":
            if f.scope!="company" or re.search(r"(?i)Konzern|weltweit|worldwide|Gruppe|group|Standort|team\b|Werk\b|pro Tag",q):
                return reject("Scope is not an employer count")
            if employer.casefold() not in (before+q).casefold() or not re.search(r"(?i)beschäftigt|arbeiten|schaffen|employs|work for",q):
                reason="Check workforce perimeter"
        else:
            reason="Confirm scope, unit and measurement date"
    else:
        reason="Semantic interpretation needs independent review"
    if profile.get("ambiguous") or not profile.get("legal"):
        reason="Confirm legal operator"
    if f.uncertain:
        reason="Provider marked uncertain"
    return finish("REVIEW REQUIRED" if reason else "ACCEPTED",reason or "Exact employer evidence and supported relationship")
