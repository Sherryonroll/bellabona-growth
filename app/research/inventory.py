"""Provisional market inventory. No directory evidence can create a verified prospect."""
import csv
import io
import re
from collections import defaultdict

from . import subjects, workforce
from .discovery import SUFFIX, cities, geography, norm
from .evidence import HOSTILE
from .exports import safe
from .sources import root

INDUSTRIES={
    "Finance and insurance":r"finanz|versicher|bank\b|banking|insurance",
    "Medical technology":r"medizintechnik|medical device|medizinprodukt",
    "IT and software":r"software|informatik|IT[- ](?:dienst|lös|consult)|systemhaus|digitalagentur",
    "Professional services":r"beratung|consulting|wirtschaftsprüf|steuerberater|kanzlei",
    "Engineering":r"ingenieur|engineering|automatisierung",
    "Media":r"verlag|druckerei|medien|marketing|agentur",
    "Logistics":r"logistik|transport|spedition|logistics",
    "Industry":r"maschinenbau|produktion|fertigung|hersteller|elektrotechnik|industrie",
    "Customer service":r"callcenter|contact cent|kundendienst|customer service",
    "Real estate":r"immobilien|real estate",
    "Retail":r"einzelhandel|großhandel|retail"}
ORG=re.compile(r"(?<![\w/-])((?:[A-ZÄÖÜ][\w&./+-]{0,40} |[a-z][\w.+-]{1,28} (?="+SUFFIX+r"\b)|& |und ){1,9}"+SUFFIX+r")\b")
HEAD=re.compile(r"(?:^|[•|]\s*|#{1,4} )(?:(?:Platz |Nr\. |#)?\d{1,3}\s*[.):–-]\s+|(?:Mieter|Tenant|Arbeitgeber|Employer|Firma):\s*)"
                r"([A-ZÄÖÜ0-9][\w&.+-]*(?: (?:& |und )?[A-ZÄÖÜ0-9][\w&.+-]*){0,6})")
BAD=re.compile(r"(?i)^(?:Arbeitgeber|Mehr|Mitarbeiter|Beschäftigte|Firmen|Jetzt|Standort|Unternehmen|Kontakt|Startseite|Impressum|Datenschutz|Tabelle|Platz|Stellenangebote|Deutschland|Top|Branche|Ranking|Der|Die|Das|Fazit|Liste|Hier|Jobs?|Ausbildung|Frankfurt|Einwohner|Bild|Foto|Personal|Bayern)(?: |$)|^\d+$")
PREFIX=re.compile(r"^(?:(?:Die|Bei|Der|Vom|Von|Das|Für|Mieter|Arbeitgeber|Gruppe von|Unternehmen|Firma|Sitz|Standort|Auch|Mit|Platz|An|In|Branche|Und|The|Zum|Im|Am|Profil|Zur|Herr|Kontakt|Logo|Daten|Mitarbeiter|Deutschland|Ranking|Jetzt|Über|Informationen) )+")


def indicator(text,cfg):
    """No company totals become local estimates. Preserve qualifiers and the source language."""
    m=re.search(r"(?i)\b"+workforce.NUM+r"\s*(?:FTE\b|Vollzeitäquivalente|Arbeitsplätze|Schreibtische|desks|seats)",text)
    if m:
        return ("FTE" if re.search("fte|Vollzeit",m[0],re.I) else "capacity",m[0])
    staff=list(workforce.STAFF.finditer(text))
    if len(staff)!=1:
        return ("multiple quantities" if staff else "unknown","")
    m=staff[0]
    if re.search(r"(?i)weltweit|global|insgesamt|konzern|worldwide|gruppe|gesamtunternehmen",text):
        kind="company/group"
    elif re.search(r"(?i)standorten|offices|locations|niederlassungen",text):
        kind="multi-site"
    elif re.search(r"(?i)einzigen standort|sole office|only location",text):
        kind="single location clue"
    elif re.search(r"(?i)am Standort |im Werk |im Büro |at the site |in der Zentrale ",text) and geography(text,cfg)=="city":
        kind="local range" if m["end"] else "local estimate" if m["mod"] else "local count"
        if re.search(r"(?i)\b(?:19|20)\d\d\b|ehemals|früher",text):
            kind="dated local clue"
    else:
        kind="scope unknown"
    return kind,m[0]


def names(row):
    """Bound each name to its own line. Shared page titles never imply a verified workplace."""
    for match in re.finditer(r"[^•\n#|]{3,1100}",row["text"]):
        line=match[0]
        if HOSTILE.search(line):
            continue
        found=list(ORG.finditer(line))
        for m in found+list(HEAD.finditer(line)):
            name=PREFIX.sub("",m[1]).strip(" .")
            if re.search(r"\b\d{5}\s+$",line[:m.start(1)]):
                name=re.sub(r"^[A-ZÄÖÜ][\w-]+\s+","",name)
            if (not name or len(subjects.key(name))<3 or len(name)>95 or BAD.search(name)
                    or re.match(r"(?i)^\d|^(?:GmbH|AG|SE|KG|eG|Co\.|und|&)(?: |$)",name)
                    or re.search(r"(?i)\b(?:Mitarbeiter\w*|Jobs|Beschäftigte|Umsatz|Einwohner)\b",name)):
                continue
            if m not in found and (found or " · " in line):
                continue
            if len(name.split())%2==0:
                parts=name.split()
                half=len(parts)//2
                if parts[:half]==parts[half:]:
                    name=" ".join(parts[:half])
            if any(x[1]!=name and name in x[1] and x.start()<=m.start(1)<x.end() for x in found) and m not in found:
                continue
            start=max(0,m.start(1)-75)
            stop=min(len(line),m.end()+155)
            for x in found:
                if x.end()<=m.start(1):
                    start=m.start(1)+m[1].find(name)
                if x.start()>=m.end():
                    stop=min(stop,x.start())
            excerpt=line[start:stop].strip()
            role="tenant" if re.search(r"(?i)mieter|tenant|mietet",excerpt) else "listed employer"
            if re.search(r"(?i)(?:vermieter|eigentümer|projektentwickler|publisher|verlag):?\s*$",line[:m.start(1)]):
                role="intermediary"
            yield name,excerpt,role


def candidate(row,name,excerpt,role,cfg,known):
    if (name not in excerpt or excerpt not in row["text"] or not root(row["url"])
            or HOSTILE.search(excerpt) or len(excerpt)>650):
        raise ValueError("Unbound evidence")
    canonical=subjects.key(name)
    place=geography(excerpt,cfg)
    postal=re.search(r"\b\d{5}\s+([A-ZÄÖÜ][\w-]+)",excerpt)
    if postal and geography(postal[1],cfg) not in ("city","approved") and place!="nearby":
        place="unknown"
    source=subjects.document_type(row)
    domain=root(row["url"]) if source not in subjects.INTERMEDIARY and subjects.association(name,row) else ""
    industry=next((k for k,p in INDUSTRIES.items() if re.search(p,excerpt,re.I)),"Unknown")
    kind,value=indicator(excerpt,cfg)
    has_scale=bool(value and kind.startswith("local") and
                   (match:=workforce.STAFF.search(value)) and workforce.integer(match["n"])>=cfg.minimum)
    if role=="intermediary" or place=="outside":
        grade,reason="D","Outside market or intermediary"
    elif place in ("city","approved") or place=="nearby" and cfg.scope=="radius":
        grade="A" if has_scale and industry!="Unknown" and role!="intermediary" else "B"
        reason="Named in target-city passage. Verify employer and workplace."
    else:
        grade,reason="C","Only a list, regional or unresolved association"
    return dict(employer=name,canonical=canonical,role=role,category=grade,reason=reason,
                city=postal[1] if postal else cfg.city if place=="city" else "Unresolved",relationship=place,
                industry=industry,workforce=kind,indicator=value,domain=domain,
                identity="Provisional",previous=canonical in known,source_type=source,publisher=root(row["url"]),
                url=row["url"],excerpt=excerpt,retrieved=row["retrieved"],published=row.get("published"),
                document=row.get("ref",""),priority={"A":3,"B":2,"C":1,"D":0}[grade],
                missing="Verify operator, address, local staffing, provision, buyer and timing")


def structured(row,cfg):
    """Keep row boundaries. Directory size columns have no independent site scope."""
    text=row["text"]
    if re.search(r"(?i)firmenmitglieder|mitgliederverzeichnis|member directory",text):
        parts=text.split(" • ")
        for name,city in zip(parts,parts[1:]):
            if norm(city) in {norm(c) for c in cities(cfg.city)} and 2<len(name)<100 and not BAD.search(name):
                yield name,name+" • "+city,"member","unknown",""
    for m in re.finditer(r"\| \d{1,3}\. ([^|•]{2,90}?) \d{5} [\w-]+ · ([^|•]{1,28} Mitarbeiter)\b",text):
        yield m[1],m[0],"directory listing","directory band",m[2]
    if re.search(r"Location\s*\|\s*Employees",text):
        for m in re.finditer(r"#\d+ \| ([^|•]{2,90}) \| [^|•]{2,70} \| ([\d.,]+[KM]?) \|",text):
            yield m[1],m[0],"directory listing","directory total",m[2]


def scan(documents,cfg,known=()):
    result=[]
    places={norm(c) for c in cities(cfg.city)}
    for row in documents:
        seen=set()
        for name,excerpt,role,kind,value in structured(row,cfg):
            if (name,excerpt) in seen or not subjects.key(name) or HOSTILE.search(excerpt):
                continue
            seen.add((name,excerpt))
            r=candidate(row,name,excerpt,role,cfg,known)
            r.update(domain="",source_type="Directory",workforce=kind,indicator=value)
            if role=="member":
                r.update(category="C",priority=1,reason="Membership alone does not establish a workplace.")
            result.append(r)
        for name,excerpt,role in names(row):
            k=(name,excerpt)
            if k in seen or subjects.key(name) in places:
                continue
            seen.add(k)
            result.append(candidate(row,name,excerpt,role,cfg,known))
    return result


def consolidate(records):
    groups=defaultdict(list)
    for r in records:
        groups[r["canonical"]].append(r)
    output=[]
    for group in groups.values():
        group.sort(key=lambda x:(-x["priority"],not x["indicator"],not x["domain"],x["industry"]=="Unknown"))
        primary=dict(group[0],mentions=len(group),sources=len({x["url"] for x in group}))
        primary["references"]=[{k:x[k] for k in ("url","excerpt","document")} for x in group[:6]]
        output.append(primary)
    return sorted(output,key=lambda r:(-r["priority"],r["previous"],r["canonical"]))


def review(documents,cfg,known,choices):
    """Rebuild a supervised screening list from retained passages, never commercial claims."""
    output=[]
    keys=set()
    for choice in choices:
        doc=documents[choice["document"]]
        name,quote=choice["employer"],choice["excerpt"]
        grade=choice["category"]
        r=candidate(doc,name,quote,choice["role"],cfg,known)
        if (grade not in ("A","B","C","D") or not name.strip() or not r["canonical"]
                or r["canonical"] in keys or not choice["reason"].strip()):
            raise ValueError("Ambiguous screening choice")
        keys.add(r["canonical"])
        refs=[]
        for ref,passage in [(r["document"],quote),*choice.get("support",[])]:
            page=documents[ref]
            if (not passage or len(passage)>650 or passage not in page["text"]
                    or HOSTILE.search(passage) or not root(page["url"])):
                raise ValueError("Unbound context")
            refs.append(dict(document=ref,url=page["url"],excerpt=passage,retrieved=page["retrieved"]))
        value=choice.get("indicator","")
        if value and not any(value in x["excerpt"] for x in refs):
            raise ValueError("Unbound workforce clue")
        permitted={"city","approved"} if cfg.scope=="municipalities" else {"city","nearby"} if cfg.scope=="radius" else {"city"}
        if grade in ("A","B") and (not any(geography(x["excerpt"],cfg) in permitted for x in refs)
                                  or choice["role"]=="intermediary"):
            raise ValueError("Missing local association")
        if grade=="A" and (not value or choice["industry"]=="Unknown" or
                           choice["workforce"] not in ("local count","dated local clue","local estimate",
                                                       "local range","local lower bound","capacity")):
            raise ValueError("Missing workplace scale")
        domain=""
        if choice.get("own_site"):
            if choice["source_type"]!="First party" or subjects.document_type(doc) in subjects.INTERMEDIARY:
                raise ValueError("Intermediary domain")
            domain=root(doc["url"])
        reason=choice["reason"]
        if (grade=="B" and choice["role"]=="member" and
                not any(x["url"]!=doc["url"] and geography(x["excerpt"],cfg)=="city"
                        and name in x["excerpt"] for x in refs)):
            grade="C"
            reason="Membership alone. Verify a separate employer and workplace source."
        local=grade in ("A","B")
        r.update(category=grade,priority={"A":3,"B":2,"C":1,"D":0}[grade],
                 reason=reason,industry=choice["industry"],domain=domain,
                 identity="Screened candidate" if local else "Excluded" if grade=="D" else "Deferred",
                 previous=r["previous"] or bool(choice.get("previous")),
                 city=r["city"] if local and r["city"]!="Unresolved" else choice.get("city","Unresolved"),
                 relationship=r["relationship"] if local else choice.get("relationship","unresolved"),
                 source_type=choice["source_type"],indicator=value,workforce=choice.get("workforce","unknown"),
                 references=refs,mentions=len(refs),sources=len({x["url"] for x in refs}))
        output.append(r)
    return sorted(output,key=lambda r:-r["priority"])


def export(records):
    buf=io.StringIO(newline="")
    cols=("employer","canonical","category","priority","reason","previous","identity","city","relationship",
          "role","industry","workforce","indicator","domain","source_type","publisher","url","excerpt",
          "retrieved","published","document","mentions","sources","missing")
    writer=csv.writer(buf,quoting=csv.QUOTE_ALL)
    writer.writerow(cols)
    writer.writerows([safe(r.get(k)) for k in cols] for r in records)
    return buf.getvalue().encode("utf-8-sig")
