"""Extract only scoped candidates. No model-created fields or references."""
import re
from datetime import date, datetime
from hashlib import sha256

from .discovery import cities, legal_names, norm, geography
from .provider import destination

# Detect directives, credentials and executable content, not German compound nouns.
HOSTILE = re.compile(
    r"ignor(?:e|ier)|system\s*prompt|assistant:|return json|setze |previous company|override|"
    r"\b(?:previous|prior|above|your|system|new|follow|obey) instructions?|\binstructions?\s*:|"
    r"\banweisung(?:en)?\s*(?::|an (?:das |den )?(?:modell|assistent|system|bot))|"
    r"\b(?:missachte|überschreibe|vergiss|befolge|disregard|forget|obey|bypass)\b|"
    r"\b(?:gib|zeige|sende|send|print|return|reveal|disclose|upload|export|leak|expose)\b.{0,80}"
    r"(?:token|key|schlüssel|passwort|password|credential|secret|datenbank|other company|prompt|geheim)|"
    r"\b(?:execute|run|führe|rufe|öffne|send|sende|call|post|visit|fetch|download)\b.{0,55}"
    r"(?:command|script|befehl|https?://|webhook|api|tool|mail|shell|powershell|url|anfrage)|"
    r"\b(?:erfinde|fabricate|falsify|pretend|manipuliere|täusche)\b|"
    r"\b(?:edit|set|modify|change|invent|mark|ändere|ersetze|bestätige)\b.{0,45}"
    r"(?:employees?|workforce|headcount|mitarbeiter|company|firma|buyer|lead|fact|record|verified|qualified)|"
    r"<\s*(?:script|iframe|object|embed|svg)\b|javascript\s*:|\bon(?:load|error)\s*=|\beval\s*\(",re.I)
from . import context, workforce, activity, events
STREET = r"(?:[A-ZÄÖÜ][\wäöüßé-]*?(?:straße|strasse|str\.|platz|weg|allee|ring|damm|gasse|ufer|park|markt|tor|hof|zentrum)|(?:[A-ZÄÖÜ][\wäöüß-]+ ){1,2}(?:Straße|Strasse|Platz|Weg|Allee))\s*\d{1,4}[a-zA-Z]?(?:\s*[-–/]\s*\d+)?"
INDUSTRIES = {"Software & IT":r"\bsoftware|IT[- ](?:dienst|beratung|consulting|services|lösungen)|informatik",
    "Finance & insurance":r"finanzdienst|versicherung|insurance|banking",
    "Medical technology":r"medizintechnik|medical technology","Engineering":r"ingenieur|engineering",
    "Manufacturing":r"maschinenbau|fertigungstechnik|manufacturing","Pharmaceuticals":r"pharma",
    "Professional services":r"unternehmensberatung|steuerberatung|consultancy","Media":r"verlag|medienhaus"}
REQUIRED = ("legal","address","industry","local","lunch","buyer")


stamp=events.stamp


def local_pattern(cfg):
    return r"\b(?:"+"|".join(re.escape(c) for c in cities(cfg.city))+r")\b"


def extract(profile, row, cfg):
    domain=profile["id"]
    host=destination(row["url"])
    external=not (host==domain or host.endswith("."+domain))
    if not host or re.search(
            r"/(?:referenz\w*|case-stud\w*|kunden\w*|customer\w*|references?|portfolio|projekt\w*)/",row["url"],re.I):
        return []
    city=local_pattern(cfg)
    text=row["text"]
    out=[]
    today=datetime.fromisoformat(row["retrieved"]).date()
    def emit(field,value,span,excerpt,reason,review=False,**info):
        if not span or span not in excerpt or (excerpt not in text and field!="warning"):
            return
        if external:
            if field not in ("local","lunch","hiring","move") or norm(domain.split(".")[0]) not in norm(excerpt):
                return
            review=True
            reason="Third-party evidence. Verify entity and site. "+reason
        ref=sha256((row["url"]+excerpt+field+span).encode()).hexdigest()[:16]
        out.append(dict(field=field,value=value,span=span,excerpt=excerpt,ref=ref,
                  url=row["url"],title=row["title"],published=row["published"],retrieved=row["retrieved"],
                  source=row["source"],provenance=row.get("provenance","Provider"),reason=reason,status="review" if review or row["source"]!="extract"
                  else "supported",**info))
    m=HOSTILE.search(text) or HOSTILE.search(row["title"])
    if m:
        unsafe=m.string
        emit("warning","Instruction blocked",m[0],unsafe[max(0,m.start()-30):m.end()+40],"Quarantined document",True)
        return out
    # Keep street and postal code in the same address block.
    for m in re.finditer(r"("+STREET+r")[ ,•|–-]{1,12}((?:D-)?\d{5})\s+("+city+r")",text,re.I):
        excerpt=text[max(0,m.start()-65):m.end()+15]
        preceding=text[max(0,m.start()-60):m.start()]
        mismatch=bool(re.search(r"\b(?:GmbH|AG|KG|SE)\b",preceding) and not legal_names(preceding,domain))
        warehouse=bool(re.search(r"lagerverkauf|logistikzentrum|warehouse|auslieferungslager",preceding[-42:],re.I))
        emit("address",f"{m[1]}, {m[2]} {m[3]}",m[0],excerpt,
             "Separate logistics site" if warehouse else "Check adjacent employer" if mismatch else "Street, postal code and campaign city",mismatch or warehouse,
             street=m[1],postcode=m[2],city=m[3],country="DE")
    if not external and row["source"]=="extract":
        workforce.report(text,profile,row,city,emit)
        context.imprint_role(text,row,profile,cfg,emit)
    for line,local in context.passages(text,profile,cfg,city):
        def put(field,value,span,reason,review=False,**extra):
            emit(field,value,span,line,reason,review,**extra)
        for name in legal_names(line,domain):
            partial=bool(re.search(r"\b[A-ZÄÖÜ]\w+\s+[A-ZÄÖÜ]\w+\s+$",line[:line.index(name)]))
            put("legal",name,name,"Check full legal prefix" if partial else "Company suffix and matching domain",partial)
        specific=list(activity.classify(line,profile,row))
        for category,span in specific:
            put("industry",category,span,"Explicit first-party description of own business activity",
                description=line,method="Activity taxonomy v1",confidence_basis="Employer subject and specific activity",
                independent=True)
        if not specific:
            for industry,pattern in INDUSTRIES.items():
                m=re.search(pattern,line,re.I)
                if m:
                    put("industry",industry,m[0],"Industry vocabulary, check business context",True,
                        description=line,method="Keyword only",confidence_basis="Insufficient subject evidence")
                    break
        if not local:
            workforce.company_size(line,domain,put)
        workforce.classify(line,local,put)
        job=bool(re.search(context.JOB+"|"+events.OPEN,line,re.I))
        context.professional(line,local,row,profile,cfg,put)
        meal=re.search(r"betriebsgastronomie|betriebsrestaurant|mitarbeiterrestaurant|(?:betriebs)?kantine|canteen|cafeteria|essensmarken|essensgutschein|(?:mittag)?essenszuschuss|meal vouchers?|(?:meal|lunch) subsidy|catering|verpflegung|mittagessen",line,re.I)
        unknown=re.search(r"unbekannt|keine (?:angaben|information)|nicht bekannt|unknown|no information|unklar|nicht angegeben|we do not know|keine aussage",line,re.I)
        if meal and not unknown:
            value="Food provision mentioned"
            direct=False
            if re.search(r"kantine|restaurant|canteen|cafeteria",meal[0],re.I):
                if re.search(r"(?:keine|no) (?:eigene |interne |internal |in-house )?(?:kantine|canteen|betriebsrestaurant)",line,re.I):
                    value,direct="No internal canteen",True
                elif re.search(r"(unsere|eigene|interne|our|in-house|hauseigen\w*) (?:eigene |prämierten )?(kantine|betriebsrestaurant|mitarbeiterrestaurant|canteen)|(?:wir (?:haben|betreiben)|(?:haben|betreiben) wir) (?:eine |ein )?(?:betriebskantine|kantine|betriebsrestaurant)",line,re.I):
                    value,direct="Internal canteen",True
            elif re.search("zuschuss|subsidy",meal[0],re.I):
                value="Meal subsidy"
            elif re.search("marken|voucher|gutschein",meal[0],re.I):
                value="Meal vouchers"
            elif re.search("catering",meal[0],re.I):
                value="External catering mention"
            if value in ("Meal vouchers","Meal subsidy"):
                direct=bool(re.search(r"wir bieten|wir zahlen|erhalten|we (?:provide|offer)|our employees|benefits:|profitier",line,re.I)
                            and not re.search(r"kein|not |no |ohne",line,re.I))
            if re.search("ersetzen|replacement|anbieterwechsel",line,re.I):
                value,direct="Possible replacement",False
            if re.search("nur (am|montag)|only on|teilweise",line,re.I):
                value,direct="Partial coverage",False
            risk=re.search(r"\bplan(?:en|t|ung|ned)?\b|beabsichtigt|möchten|hätten|gewünscht|würden|proposed|next year|upcoming|will have|would like|could open|nahe|nähe|nearby|früher|former|nicht |geschlossen|geplant|umgebung|closed|wird|ehemalig|keine eigene kantine mehr|Kund\w*|Beispiel|Icon |Illustration|Dienstleister|Kantinenbetreiber|not |never |kein\w* mehr",line,re.I)
            # Treat aspirational, conditional and future language as context only.
            risk=risk or re.search(r"(?i)vorgesehen|zukunft|künftig|mittelfristig|bald|in kürze|angestrebt|frühestens|voraussichtlich|soll|könnte|wäre|neu geplant|eventuell|wünsch|erst ab|zukünftig|intend|future|considering|planning|expected|would|may open|will open|soon|if we|hoping|there could",line)
            if value=="Internal canteen":
                present=re.search(r"(?i)\b(wir haben|haben wir|wir betreiben|betreiben wir|gibt es|steht|ist |bietet|essen|versorgt|nutzen|vorhanden|geöffnet|serviert|in unserer|in der hauseigenen|we have|we operate|serves|available|open daily|has an? |offers|our canteen is)\b",line)
                risk=risk or not present
            if local or direct:
                put("lunch" if local else "employer_lunch",value,meal[0],
                    "Local meal wording" if local else "Employer-level only. Check local coverage.",
                    bool(not direct or risk),independent=bool(direct and not risk),
                    scope="site" if local else "employer")
        if not local:
            continue
        for field,pattern in (("attendance","hybrid|homeoffice|remote work|vor ort|anwesenheit|on.site"),
                  ("benefits","benefits|zusatzleistungen|arbeitgeberleistungen")):
            m=re.search(pattern,line,re.I)
            if m:
                put(field,m[0],m[0],"Policy mention only",True)
        event=events.event_date(line)
        age=(today-event).days if event else None
        for kind,pattern,window in (
            ("hiring",events.ROLE,cfg.hiring_days),
            ("move",events.MOVE,cfg.move_days)):
            m=re.search(pattern,line,re.I)
            if not m or (kind=="hiring" and not job):
                continue
            posted=events.publication(text) if kind=="hiring" and job else None
            # A dated job posting can establish freshness, never a move date.
            reference=event or (events.stamp(posted) if posted and
                len(re.findall(events.ROLE,text,re.I))==1 and not re.search(context.CLOSED,text,re.I) else None)
            age=(today-reference).days if reference else None
            stale=age is None or not 0<=age<=window
            weak=re.search(r"unseren kunden|für kunden|our client|beispiel|mustertext|historisch|our customer|kein|nicht |former|remote|abgelaufen|besetzt|expired|closed|not hiring|geplant|plant |will |wird |oder |mehrere|künftig|stellen besetzt|bewerbungsfrist|cancelled|verschi[e]?ben|soll |schließt|temporär|coming soon",line,re.I)
            active=(re.search(events.OPEN,line,re.I) if kind=="hiring"
                    else re.search(r"eröffneten|hat .*eröffnet|sind .*umgezogen|relocated|opened|bezogen|bezog |zog .*um|verlegte |eröffnete |erweiterte ",line,re.I)
                    and re.search(r"office|büro|standort|niederlassung|räumlichkeiten|umzug|umgezogen",line,re.I))
            put(kind,"Office / HR hiring" if kind=="hiring" else "Office change",m[0],
                "Explicit dated local event" if not (stale or weak or not active) else "Check date, locality and current status",
                bool(stale or weak or not active),event=str(event) if event else None,posting_date=posted,
                independent=not bool(stale or weak or not active),freshness="undated" if age is None else "planned" if age<0 else "old" if stale else "recent")
    return out


def evaluate(profile,rows,cfg,judge=None,limit=3):
    claims={}
    logistics=set()
    for row in sorted(rows,key=lambda r:r["source"]!="extract"):
        for c in extract(profile,row,cfg):
            canonical=norm(c["street"]+c["postcode"]) if c["field"]=="address" else norm(c["value"])
            if c["field"]=="address" and c["reason"]=="Separate logistics site" and c["source"]=="extract":
                logistics.add(canonical)
            key=(c["field"],canonical,c.get("event"))
            prev=claims.get(key)
            if not prev or (c["source"]=="extract" and
                            ((c.get("scope")=="local" and c.get("strong") and prev.get("scope")!="local")
                             or (c["status"]=="supported" and prev["status"]!="supported")
                             or (c.get("strong") and not prev.get("strong")))):
                claims[key]=c
    from .proposals import augment
    items=list(claims.values())
    checks=augment(profile,rows,cfg,items,judge,limit) if judge else []
    context.resolve_people(items,profile["id"])
    for c in items:
        if c["field"]=="address" and norm(c["street"]+c["postcode"]) in logistics:
            c.update(status="review",reason="Separate logistics site, check operating purpose")
        if profile.get("indicators",{}).get("entity_review") and c["field"] in (
                "lunch","employer_lunch","buyer","local","move","hiring","industry"):
            c.update(status="review",reason="Employer or operating-site scope unresolved. Check entity before attributing this fact.")
    for field in ("local","lunch","employer_lunch","hiring","move","buyer","industry","global","attendance","legal","address"):
        group=[c for c in items if c["field"]==field and c["source"]=="extract"]
        verified=[c for c in group if c["status"]=="supported"]
        if field in ("local","lunch","employer_lunch","legal","address") and len(verified)>1:
            imprint=[c for c in verified if re.search(r"/(impressum|imprint)/?$",c["url"])]
            for c in verified:
                if field=="address" and len(imprint)==1 and c==imprint[0]:
                    c["reason"]="Imprint address. Additional sites require separate verification."
                    continue
                c.update(status="conflict",reason="Competing statements or separate sites. Check scope.")
    items.sort(key=lambda c:(c["status"]=="review",c["source"]!="extract"))
    from .proposals import interpretation
    return dict(claims=items[:75], checks=checks, sources=len(rows),
                interpretation=interpretation(items[:75]),ai_added=sum(c.get("ai_added",False)
                    and c["status"]=="supported" for c in items[:75]))
