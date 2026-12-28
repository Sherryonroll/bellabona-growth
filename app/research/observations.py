"""First-party, scoped commercial observations on compact source text."""
import re
from . import context
from .discovery import norm
from .subjects import key
from .workforce import NUM, UNIT, integer


def department(role):
    for pattern,label in [(r"Verwaltung/Personal","Administration and HR"),
            (r"HR|People|Personal","HR"),(r"Verwaltung|Office|Büro","Administration"),
            (r"Facility|Workplace|Standort","Workplace"),(r"Einkauf|Procurement","Procurement")]:
        if re.search(pattern,role,re.I):
            return label
    return "Other"


def extract(text,row,profile,cfg,city,emit,benefits_only=False):
    name=profile.get("legal") or profile["name"]
    own=key(name)
    if not own:
        return
    career=re.search(r"(?i)/(?:karriere|career[s]?|benefits|jobs)(?:/|$)",row["url"])
    def record(field,value,m,scope="employer",review=False,**kw):
        if benefits_only and field not in ("funding","benefits","hybrid_policy","recruiting"):
            return
        emit(field,value,m[0],m[0],"Scoped first-party wording. Check site and current terms.",review,
             scope=scope,independent=not review,**kw)

    # A subsidiary's public service description is group context, never a site meal claim.
    match=re.search(r"(?i)[^•]{0,87}Tochtergesellschaft der [^•]{1,85}\.[^•]{0,145}(?:Catering|Kantinenbetrieb)",text)
    if match and own in norm(match[0].split("Tochtergesellschaft")[-1]):
        record("group_catering","Catering subsidiary",match,"group",True)
    if row["source"]!="extract":
        return
    if benefits_only:
        benefits(text,record)
        return
    for m in re.finditer(r"\b("+context.PERSON+r")\s*•\s*("+context.ROLE+r")(?=\s*(?:•|$))",text):
        if department(m[2])=="Other" or re.search("Geschäftsführ|Managing Director",m[2],re.I):
            continue
        if not re.search(r"/(?:team|people|management|leadership)(?:/|$)",row["url"],re.I):
            continue
        lead=text[max(0,m.start()-80):m.start()]
        if re.search(context.JOB+"|"+context.FORMER,lead,re.I) or context.other_employer(lead,profile):
            continue
        if re.search(r"Team|Management|Personal|Office|Leitung|Kontakt|Karriere|Company|Unternehmen|Deutschland",m[1]):
            continue
        def put(field,value,span,reason,review=False,**kw):
            emit(field,value,m[0],m[0],reason,review,**kw)
        context.professional(m[1]+", "+m[2],False,row,profile,cfg,put)

    # A located headquarters sentence may carry over to the immediate "Hier" sentence only.
    hq=re.compile(r"([^•.]{0,92}?\b"+city+r"\.\s+Hier arbeiten (?:rund|etwa|ca\.) ("+NUM+r") "+UNIT+
                  r" in der Unternehmenszentrale)\b",re.I)
    for m in hq.finditer(text):
        if own in norm(m[1]) and not re.search(r"(?i)kunde|partner|früher|geplant",m[0]):
            record("local",m[1],m,"site",kind="approximate",lower=None,upper=None,
                   approximate=integer(m[2]),unit="employees",site_evidence=cfg.city)
    # Scope the location block separately from other offices on a group domain.
    for m in re.finditer(r"([^•|]{2,82}?\b(?:GmbH(?: & Co\. KG)?|AG|SE))\s*•\s*(?:Location|Standort) "+city+
                         r"\s*•\s*(?:Address|Adresse|Anschrift)\s*•\s*[^•]{3,76}•\s*\d{5}\s+"+city,text):
        if key(m[1].strip())==own:
            emit("legal",m[1].strip(),m[1].strip(),m[0],"Named operator of this address",operator=True,independent=True)
    for m in re.finditer(r"("+re.escape(name)+r"(?: (?:SE|AG|GmbH))?) Standort "+city,text[:245]):
        if key(m[1])==own:
            emit("legal",m[1],m[1],m[0],"Employer named in local report heading",independent=True)

    for pattern,industry in [
        (r"Hersteller von Software für [^•.]{4,90}","Software & IT"),
        (r"[^•.]{0,170}Konsumfinanzierungslösungen","Finance & insurance"),
        (r"Druckstandort "+city+r" [^•.]{0,50}Tiefdruckrotationen","Printing"),
        (r"im Werk "+city+r" die Produktion [^•.]{0,90}Dieselmotors","Manufacturing")]:
        for m in re.finditer(pattern,text,re.I):
            nearby=text[max(0,m.start()-120):m.end()]
            if own in norm(row["title"]+" "+text[:340]+" "+nearby) and not re.search(r"(?i)kund\w*|client|beispiel",m[0]):
                record("industry",industry,m)
    for m in re.finditer(r"(?i)(?:Neben den deutschen )?Standorten in [^•]{15,260}•\s*Zahlen, Daten, Fakten\s*•\s*("+NUM+r") Mitarbeiter\b",text):
        if own in norm(m[0]):
            record("company_staff",m[1]+" employees across locations",m,"multiple sites",unit="employees")
    for m in re.finditer(r"(?i)Nach dem Hochlauf [^•.]{0,175}(?:Drei|Zwei)schicht[- ]Betrieb",text):
        if re.search(city.replace(r"\b","")+r"er?\b",m[0],re.I):
            record("shift_plan","Planned shift operations",m,"production line",True)
    for m in re.finditer(r"(?i)Am Standort befinden sich die Bereiche [^•.]{0,125}Human Resources[^•.]{0,30}Einkauf",text):
        if re.search(r"(?i)Standort "+city,text[:220]):
            record("department","HR and purchasing",m,"site")
    for m in re.finditer(r"(?i)Leiter Service- und Facility Management",text):
        record("department","Facilities function",m,review=True)
    for m in re.finditer(r"(?i)Die Firmen [^•]{3,174} ge-? ?hören beide zur [^•]{2,70}? GmbH",text):
        if own in norm(m[0]):
            record("ownership",m[0],m,"group")
    for m in re.finditer(r"(?i)Nutzungsaufnahme einer Lagerhalle in 20\d\d",text):
        if re.search(city,text[:220],re.I):
            record("operations",m[0],m,"site")
    if not career:
        return
    benefits(text,record)


def benefits(text,record):
    for m in re.finditer(r"(?i)(?:Hybrides Arbeiten|hybrid working|hybrid work)\b|"
                         r"Zuschuss (?:von )?(?:rund )?\d+ ?% zum Deutschlandticket|"
                         r"Gesundheitstag|Altersvorsorge|kulinarische\s*•\s*Mitarbeiterevents",text):
        lead=text[max(0,m.start()-60):m.start()].split("•")[-1]
        if re.search(r"(?i)kein|nicht|ohne|plan|früher|former|not |no |wunsch|kunde|beispiel",lead):
            continue
        field="hybrid_policy" if "hybrid" in m[0].lower() else "funding" if "%" in m[0] else "benefits"
        record(field,"Employer-funded benefit" if field=="funding" else m[0],m)
    for m in re.finditer(r"People (?:&|and) Culture\s*•\s*("+context.PERSON+r")\s*•",text):
        record("recruiting",m[1]+" · People & Culture",m,"recruitment",True)


def food(line,local,put):
    """Offer language is stronger than a standalone food keyword."""
    if re.search(r"(?i)kein|nicht|ohne|unbekannt|\bno\b|not |never|former|plan|will |kund|nearby|früher|closed|geplant|wird|hätte|könnte|würde|beispiel|geschlossen|extern|umgebung|nähe|\?",line):
        return
    for pattern,value in [
        (r"(?:essen|mittagessen|currywurst|lunch|speisen|verpflegung|food)\s+(?:in (?:der|unserer|the)|im|at the) (?:Kantine|Betriebsrestaurant|Mitarbeiterrestaurant|Personalrestaurant|Cafeteria|Bistro|staff restaurant|canteen)\b","Internal canteen"),
        (r"(?:unser|our|von der|from the)\w* Barista[- ]Bar","Barista bar"),
        (r"(?:wir bieten|we offer|wir haben|we have) (?:ein\w* |a |an? |our )?(?:Personalrestaurant|Bistro|Cafeteria|staff restaurant)\b","Internal canteen"),
        (r"(?:wir bieten|we offer) (?:eine[n]? |a )?(?:Mittagessenzuschuss|lunch allowance)","Meal subsidy"),
        (r"(?:wir bieten|we offer) (?:eine |kostenlose )?(?:Mitarbeiterverpflegung|Verpflegung|employee catering)","Employee catering")]:
        m=re.search(pattern,line,re.I)
        if m:
            put("lunch" if local else "employer_lunch",value,m[0],"Explicit food benefit. Coverage unresolved.",
                scope="site" if local else "employer",independent=True)
