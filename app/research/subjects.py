"""Document-level attribution. A supported mention can exist without a corporate URL."""
import re
from .discovery import geography, norm, cities, legal_names, SUFFIX
from .sources import root

TOKEN=r"(?:[A-ZÄÖÜ][\wÄÖÜäöüß+-]{1,34}|Co\.|eG)"
NAME=TOKEN+r"(?: (?:& |and )?"+TOKEN+r"){0,4}"
ACTION=(r"zieht (?:nach|um|in)|mietet (?:neue )?Büro|eröffnet|bezieht|verlegt|erweitert|"
        r"sucht (?:Verstärkung|ein)|beschäftigt|schafft neue|opens |relocates |is hiring")
LABELS={"owner":"Eigentümer|Vermieter|property owner","developer":"Projektentwickler|developer",
        "parent":"Muttergesellschaft|parent company","subsidiary":"Tochtergesellschaft|subsidiary",
        "operator":"Betreibergesellschaft|local operator",
        "agency":"Personalvermittlung|Agentur|recruiter","tenant":"Mieter|tenant",
        "employer":"Arbeitgeber|employer|hiring organization"}
INTERMEDIARY={"Recruitment aggregator","Recruitment agency","Chamber of commerce","Business directory",
              "Property announcement","Trade publication","News publication"}


def key(name):
    return norm(re.sub(r"\s+(?:"+SUFFIX+r"|eG)$","",name,flags=re.I))


def document_type(row):
    text=row["title"]+" • "+row["text"]
    path=row["url"].split("/",3)[-1]
    for label,pat in (
        ("Chamber of commerce",r"\bIHK\b|Industrie- und Handelskammer|chamber of commerce"),
        ("Recruitment agency",r"personalvermittlung|für unseren kunden|our client|recruitment agency"),
        ("Recruitment aggregator",r"jobportal|jobbörse|stellenangebote in|jetzt bewerben.*arbeitgeber:"),
        ("Business directory",r"firmendatenbank|große arbeitgeber|größten arbeitgeber|große unternehmen|business directory|firmen in |gewerbeverzeichnis"),
        ("Property announcement",r"mietfläche|grundstücksfläche|vermieter:|mieter:|eigentümer:|objekte/"),
        ("Corporate report",r"umwelterklärung|geschäftsbericht|annual report|nachhaltigkeitsbericht"),
        ("Corporate press release",r"pressemitteilung|press release|presse/|press-release"),
        ("Employer benefit page",r"mitarbeiterbenefits|arbeitgeberleistungen|employee benefits"),
        ("Job advertisement",r"m/w/d|arbeitgeber:|we are hiring|jetzt bewerben|hiring organization"),
        ("Trade publication",r"fachzeitschrift|branche/|fachmagazin|handel und industrie|› "),
        ("News publication",r"zeitung|nachrichten|news/|artikel/|redaktion|newsroom")):
        if re.search(pat,text+" "+path,re.I):
            return label
    return "Unknown"


def inspect(row,cfg):
    from .evidence import HOSTILE
    publisher=root(row["url"])
    text=row["title"]+" • "+row["text"]
    actors={}
    found={}
    kind=document_type(row)
    result=dict(document_type=kind,subjects=[],owner=None,agency=None,tenant=None,developer=None)
    if not publisher or HOSTILE.search(text):
        return dict(result,document_type="Quarantined")
    for role,pattern in LABELS.items():
        m=re.search(r"(?i:"+pattern+r")\s*:\s*("+NAME+r")",text)
        if m:
            actors[role]=re.split(r"\s+(?:Als|Wir|Unser|Jetzt|Zum|In|Für|Mit)\b",m[1])[0]
    meta=row.get("hiring_organization")
    if meta and re.fullmatch(NAME,meta) and not HOSTILE.search(meta):
        actors["employer"]=meta
    result.update({k:v for k,v in actors.items() if k!="employer"})
    city=geography(text,cfg)
    local=city=="city"
    def add(name,relation,excerpt,reason=None):
        name=re.sub(r"^(?:(?:Die|Der|Das|Bei|Unternehmen|Firma|The|Zum|Am|Im|Ab|Von|Für) )+","",name.strip())
        if cfg.commercial:
            name=re.sub(r"^(?:Technologie-Riese|Softwarekonzern|Industriekonzern|Automobilhersteller) ","",name)
            if re.fullmatch(r"(?i)mitarbeit\w*|beschäftigte\w*|arbeitgeber|belegschaft",name):
                return
        if not (2<=len(key(name))<=70 and re.fullmatch(NAME,name)) or name.casefold() in (
                "standort","unternehmen","firma","geschäftsstelle","neuer standort","stadt","vermieter","arbeitgeber",
                "der","sie","wir","mieter","standortwechsel","anbieter","geschäftsführung","niederlassung"):
            return
        if name.endswith((" Unternehmen"," Standort"," Büro"," Niederlassung")):
            return
        if any(norm(place)==norm(name) for place in cities(cfg.city)):
            return
        if name in (actors.get("agency"),actors.get("owner"),actors.get("developer")) and name!=actors.get("employer"):
            return
        if not local:
            reason="Verify geography"
        if re.search(r"(?i)unseren kunden|our client|undisclosed",text) and relation!="employer":
            reason="Employer not disclosed"
        if key(name) in found:
            return
        found[key(name)]=dict(name=name,relation=relation,excerpt=excerpt,url=row["url"],publisher=publisher,
            location=city,domain=None,reason=reason or "Explicit subject. Verify official site.",
            status="Review" if reason else "Provisional")
    for relation in ("employer","tenant","operator"):
        if relation in actors:
            add(actors[relation],relation,actors[relation])
    for part in (row["title"],row["text"]):
        if cfg.commercial:
            for m in re.finditer(r"\b("+NAME+r" (?:GmbH|AG|SE|KG))[, ]+(?:mit |hat |mit rund )?\d[\d.]* (?:Mitarbeiter|Beschäftigte)",part):
                add(m[1],"workforce",m[0])
            for m in re.finditer(r"(?:^|[•|] )("+NAME+r" (?:GmbH|AG|SE|KG))[, ]+(?:Standort|Werk|Niederlassung) [^•.]{2,80}",part):
                if geography(m[0],cfg)=="city":
                    add(m[1],"workplace",m[0])
        for m in re.finditer(r"\b("+NAME+r")\s+("+ACTION+r")[^•!?]{0,112}",part):
            relation="hiring" if m[2].startswith(("sucht","is hiring")) else "workforce" if m[2]=="beschäftigt" else "move"
            reason=None
            if re.search(r"für (?:einen|unseren) Kunden|an den Standorten|mehrere Standorte",m[0]):
                reason="Check beneficiary or multi-site statement"
            if re.search(r"\b(?:in|nach|am Standort) [A-ZÄÖÜ]",m[0]) and geography(m[0],cfg)!="city":
                reason="Confirm the location of this event"
            add(m[1],relation,m[0],reason)
        for m in re.finditer(r"\b(?:hat|eröffnete) ("+NAME+r") (?:ein|eine|seine|am|in|das) .{0,85}?(?:Büro|Niederlassung|Standort)[^•]{0,72}",part):
            add(m[1],"move",m[0])
        for m in re.finditer(r"(?:### |^|• )("+NAME+r"), (?:Werk|Standort|Niederlassung) [^•.]{2,94}",part):
            add(m[1],"workplace",m[0],None if geography(m[0],cfg)=="city" else "Check branch")
        if re.search(r"(?i)arbeitgeber|unternehmen|firmen|directory",text):
            for m in re.finditer(r"\|\s*("+NAME+r")\s*\|[^|]{1,85}\|\s*\d[\d.]*\+?",part):
                add(m[1],"directory",m[0])
            for m in re.finditer(r"(?:^| - )("+NAME+r" (?:SE|AG|GmbH|KG)):",part):
                add(m[1],"directory",m[0])
        if re.search(r"(?i)mitarbeiter|beschäftigte",text) and re.search(r"(?i)am standort",text):
            for m in re.finditer(r"\b(?:bei|fordert von|verhandelt mit|arbeitet für) (?:der |dem )?("+NAME+r") (?=[a-zäöü])",part):
                add(m[1],"workforce",m[0])
        for m in re.finditer(r"(?i:Arbeitgeber|Employer|Firma|Company)\s*:\s*("+NAME+r" (?:GmbH|AG|SE|KG))(?=\s*[•|.,]|$)",part):
            add(m[1],"directory",m[0])
    # A job without an identified employer remains review-only even on a plausible domain.
    if kind=="Job advertisement" and not found:
        result["unresolved_employer"]="Verify hiring organization before attributing this vacancy"
    # A sole named subject in a local announcement can justify an identity lookup.
    legal=list(dict.fromkeys(re.findall(r"\b("+NAME+r" (?:GmbH|AG|SE|KG))\b",row["text"])))
    if not found and len(legal)==1 and not actors and re.search(r"(?i)neue büro|eröffnet|standortwechsel",text):
        add(legal[0],"mention",legal[0],"Confirm event subject")
    result["subjects"]=list(found.values())[:20]
    return result


def association(name,row):
    """Match the named entity against an imprint, masthead or corporate statement."""
    stem=norm(root(row["url"]).split(".")[0])
    if len(stem)<3 or not (key(name)==stem or norm(name.split()[0])==stem):
        return False
    label=row["title"]
    text=row["text"]
    if re.search(r"(?i)impressum|imprint",label+" "+row["url"]):
        return any(key(x)==key(name) for x in legal_names(text,root(row["url"])))
    if key(name)==norm(label.split("|")[-1].strip()):
        return True
    if len(key(name))<3:
        return False
    return bool(key(name) in norm(text) and re.search(r"(?i)standort|büro|niederlassung|team",text)
                and re.search(r"(?i)/presse/|/press/|/standorte/|/ueber-uns/",row["url"]))


def official(row,record,profile):
    """Block publisher and tenant confusion even if their domains appear in the title."""
    if record["document_type"]=="Quarantined":
        return False
    domain=profile["id"]
    name=profile.get("legal") or profile["name"]
    linked=[s for s in record["subjects"] if s["status"]!="Review"]
    same=any(key(s["name"])==key(name) for s in linked)
    if linked and not same:
        return False
    if record["document_type"] in INTERMEDIARY:
        return same and any(s["relation"] in ("workforce","hiring","move","employer")
                            and key(s["name"])==key(name) for s in linked)
    return bool(profile.get("legal") and legal_names(row["title"]+" • "+row["text"],domain)
                or same and association(name,row))
