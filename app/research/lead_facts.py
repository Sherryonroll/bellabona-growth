"""Deterministic, site-scoped evidence for the operator workflow. Never execute source text."""
import re
from datetime import date
from hashlib import sha256
from urllib.parse import urlsplit

from . import lead_reading as reading
from .discovery import cities
from .evidence import HOSTILE
from .events import event_date, publication, ROLE, OPEN, MOVE
from .provider import destination, clean
from .subjects import key

REQUIRED = ("website", "address", "workforce", "industry", "canteen", "buyer")
VALID = {"Verified", "Supported estimate"}
UNKNOWN = "Unknown"
NAME = r"[A-ZÄÖÜ][a-zà-öø-ÿäöüß-]{1,28}"
FULL_NAME = NAME+r" (?:(?:von|van|de|der|den|zu) ){0,2}"+NAME
TITLE = (r"Office Manager(?:in)?|Head of (?:HR|People|Operations|Facilities|Finance|Procurement|Workplace)|"
         r"(?:HR|Finance|Operations|Procurement|Workplace|Facility|Facilities|People and Culture) Manager(?:in)?|"
         r"Personal(?:leitung|leiterin|leiter)|Büroleitung|Standortleit(?:er|erin|ung)|"
         r"Geschäftsführ(?:er|erin|ung)|Managing Director|Leitung (?:Finanzen|Personal|Einkauf)|"
         r"Einkaufsleit(?:er|erin|ung)|CFO|Chief Financial Officer|CEO")
PERSON = re.compile(rf"(?P<role>{TITLE})\s*[:–|]\s*(?P<name>{FULL_NAME})\b|"
                    rf"(?P<who>{FULL_NAME})\s*[,|–]\s*(?P<title>{TITLE})\b")
BAD = re.compile(r"(?i)unser(?:e[nm]?|er)? kunden|(?:für|bei) kunden|customer (?:story|ref)|our client|"
                 r"referenzprojekt|fallstudie|recruiting agency|personalvermittlung|vermieter:|mieter:|parent company:")
STAFF = reading.STAFF
MEALS = re.compile(r"(?i)\b(?:betriebseigene[nrs]?\s+)?(?:betriebsrestaurant|mitarbeiter[- ]?(?:restaurant|kantine)|kantine|"
                   r"essenszuschuss|(?:mitarbeiter)?verpflegung|mittagessen|lunch benefit|staff restaurant|"
                   r"cafeteria|canteen|lunch subsidy|meal subsidy|cateringanbieter|lunch provider)\b")
TAXONOMY = (
    ("Optical manufacturing", r"brillenhersteller|eyewear manufacturer"),
    ("Engineering and IT services", r"engineering and IT services|IT- & Engineering Freelancer|Ingenieur- und IT-Dienstleist"),
    ("Software and technology", r"softwareentwicklung|software development|softwarehersteller|IT-Dienstleister|software company"),
    ("Finance",r"finanzdienstleister|financial services|kreditinstitut"),
    ("Professional services",r"unternehmensberatung|steuerberatung|consulting services"),
    ("Healthcare administration",r"krankenhausverwaltung|healthcare administration"),
    ("Manufacturing",r"maschinenbau|manufacturing|industrielle fertigung"),
    ("Logistics",r"logistikdienstleister|logistics services"),
)
EXCLUDE_SCALE = re.compile(r"(?i)weltweit|global|regional|in der region|deutschlandweit|national|FTE|Vollzeitäquivalente|"
                           r"kapazität|capacity|seats|plätze|mehrere[nr]? standort|planned|geplant|zukünftig|werden|"
                           r"konzern|group-wide|bis zu|up to|insgesamt an|davon|auszubildende|interviews")
PLACE = r"standort|büro|office|hauptsitz|niederlassung|werk|zentrale|branch|site|factory|headquarters|plant"
OTHER = re.compile(r"(?i)\b(?:GmbH|AG|SE|KG|UG|Ltd)\b")


def iso(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def fact(value=UNKNOWN, status=UNKNOWN, page=None, excerpt="", *, scope="Unknown", method="No accepted source",
         confidence="Unknown", **detail):
    page=page or {}
    url=page.get("url","")
    seen=page.get("retrieved") or page.get("observed")
    quote=clean(excerpt,320)
    ref=sha256(str((value,url,seen,quote,scope,method)).encode()).hexdigest()[:16] if url else ""
    return dict(value=value,status=status,url=url,ref=ref,retrieved=seen,published=page.get("published"),
                confidence=confidence,scope=scope,method=method,excerpt=quote,**detail)


def aliases(cfg):
    places=list(cities(cfg.city))
    if cfg.scope=="municipalities" or (cfg.scope=="radius" and getattr(cfg,"regional",False)):
        places.extend(cfg.municipalities)
    return list(dict.fromkeys(places))


def related(host, domain):
    return bool(host and domain and (host==domain or host.endswith("."+domain)))


def location(text,cfg):
    match=re.search(r"(?i)\b(?:"+"|".join(re.escape(x) for x in aliases(cfg))+r")\b",text)
    return match[0] if match else None


def parts(text):
    return re.split(r"(?<!\d\.)(?<=[.!?])\s+(?=[A-ZÄÖÜ])|[•\n;]",text)


def same_subject(line,profile):
    # A direct host may publish material about another employer.
    if BAD.search(line):
        return False
    stripped=re.sub(re.escape(profile["name"]), "", line,flags=re.I)
    return not OTHER.search(stripped)


def address_claim(page,text,cfg):
    towns="|".join(re.escape(t) for t in aliases(cfg))
    if cfg.scope=="radius":
        towns+=r"|[A-ZÄÖÜ][a-zäöüß-]{2,36}"
    addr=re.compile(r"(?<!\w)((?:[A-ZÄÖÜ][\wäöüß.-]*[- ]){0,2}[\wäöüß.-]+(?:straße|strasse|str\.|weg|platz|ring|allee|park|gasse|damm|markt|ufer)"
                    r"\s+\d{1,4}[a-z]?)\s*[,•|]?\s*(\d{5})\s+("+towns+r")\b",re.I)
    for m in addr.finditer(text):
        context=text[max(0,m.start()-105):m.end()+45]
        if not re.search(r"\b(?:"+PLACE+r")\b",context,re.I) or BAD.search(context):
            continue
        if re.search(r"(?i)registersitz|ehemalig|formerly|ehemals|umgezogen von|registered (office|seat)",context):
            continue
        street=re.split(r"(?i)\b(?:"+PLACE+"|"+towns+r")\s+",m[1])[-1]
        if not street or OTHER.search(street):
            continue
        distance=None
        if not location(m[3],cfg):
            km=re.search(r"(\d{1,3}(?:[.,]\d+)?)\s*km\s+(?:von|from)\s+(?:"+
                         "|".join(re.escape(c) for c in aliases(cfg))+r")\b",context,re.I)
            if not km or float(km[1].replace(",","."))>cfg.radius:
                continue
            distance=float(km[1].replace(",","."))
        yield f"{street}, {m[2]} {m[3]}",m[3],context,distance


def same_imprint(profile,page,cfg,today):
    """Match fragmented, first-party legal notices on both entity and exact postal address."""
    path=urlsplit(page["url"]).path.rstrip("/")
    if path.lower() not in ("/impressum","/imprint") or not PERSON.search(page["text"]):
        return None
    if not same_subject(page["text"],profile) or len(list(PERSON.finditer(page["text"])))!=1:
        return None
    def normalize(text):
        return re.sub(r"[\s,•|]+"," ",text).strip().casefold()
    anchor=normalize(profile.get("prior",{}).get("address",{}).get("value",""))
    body=normalize(page["text"])
    towns="|".join(re.escape(t) for t in aliases(cfg))
    for other in profile["seeds"]:
        if (destination(other["url"])!=destination(page["url"]) or urlsplit(other["url"]).path.rstrip("/")!=path
                or other is page or HOSTILE.search(other["text"]) or BAD.search(other["text"])):
            continue
        seen=iso(other["retrieved"])
        if not seen or not 0<=(today-seen).days<=365:
            continue
        pattern=re.escape(normalize(profile["name"]))+r" ([\w.-]+(?: [\w.-]+){0,3} \d{1,4}[a-z]? \d{5} (?:"+towns+r"))\b"
        match=re.search(pattern,normalize(other["text"]),re.I)
        if match and match[1] in body and (not anchor or anchor==match[1]):
            return fact(profile["name"],"Verified",other,match[0],scope="Employer",
                        method="Legal entity and site match",confidence="High")
    return None


def at_site(text,cfg):
    town="(?:"+"|".join(re.escape(t) for t in aliases(cfg))+")"
    marker="(?:"+PLACE+")"
    return bool(re.search(r"\b(?:"+marker+r"\s+(?:(?:in|at|von) )?"+town+"|"+town+
                          r"[- ]"+marker+r"|in "+town+r" (?:arbeiten|beschäftigen wir|we employ))\b",text,re.I))


def regional(page,profile,cfg):
    """Only explicit, dated employer profiles can support a secondary estimate."""
    text=page["title"]+" "+page["text"]
    return bool(destination(page["url"]) and not HOSTILE.search(text) and not BAD.search(text)
        and iso(page.get("published")) and location(text,cfg) and profile["name"].casefold() in text.casefold()
        and re.search(r"(?i)regional employer profile|employer report|Arbeitgeberprofil|Unternehmensprofil|"
                      r"Standortbericht|Industrie- und Handelskammer|\bIHK\b",page["title"]))


def amount(m):
    return int(re.sub(r"[.,]","",m))


def events_for(page,profile,cfg,today,own):
    """Match change wording in a single sentence. Preserve reasons even for rejected clues."""
    for line in parts(page["text"]):
        if not line or len(line)>1800:
            continue
        role=re.search(ROLE,line,re.I)
        hiring=role and re.search(OPEN+r"|\bsucht\b|vacancy|offene stelle|job posting",line,re.I)
        move=re.search(MOVE+r"|eröffnete|erweiterten|hired new offices",line,re.I)
        if move and (reading.NO_EVENT.search(line) or not reading.MOVE_CONTEXT.search(line)):
            move=None
        if hiring and not re.search(r"(?i)sucht|hiring|vacancy|wir suchen|offene stelle\b|apply now|bewerben|job posting",line):
            hiring=None
        policy=re.search(r"wir kehren ins büro zurück|we are returning to the office|wir erweitern unsere zusatzleistungen|"
                         r"we are expanding employee benefits|wir haben den cateringanbieter gewechselt|we changed our catering provider",line,re.I)
        if not (hiring or move or policy):
            continue
        kind="Hiring" if hiring else "Office change" if move else "Workplace policy"
        local=location(line,cfg)
        stamp=event_date(line)
        if hiring and not stamp and len(re.findall(ROLE,page["text"],re.I))==1:
            stamp=iso(page.get("published") or publication(page["text"]))
        limit=cfg.hiring_days if hiring else min(cfg.move_days,365) if move else 180
        period,stale=reading.event_period(line,stamp,today,limit)
        age=(today-stamp).days if stamp else None
        named=profile["name"].casefold() in line.casefold()
        state,why="Detected clue","Missing employer or site attribution"
        if not same_subject(line,profile) or (not own and not named):
            state,why="Rejected event","Unrelated employer or intermediary"
        elif hiring and page.get("hiring_organization") and key(page["hiring_organization"])!=key(profile["name"]):
            state,why="Rejected event","Named hiring organization does not match"
        elif hiring and re.search(r"(?i)\b(?:vacancy closed|no longer (?:open|available|accepting)|position filled|"
                                  r"stelle.{0,32}besetzt|nicht mehr verfügbar|bewerbungsfrist abgelaufen|expired)\b",page["text"]):
            state,why="Rejected event","Vacancy closed or expired"
        elif stale:
            state,why="Historical event","Year outside the event window"
        elif not local:
            why="No matching site in the event sentence"
        elif re.search(r"(?i)\b(?:geplant|plant|künftig|proposed|will open|plans to|ehemalig|geschlossen|closed|besetzt|expired|kein\w*|not hiring|bewerbungsfrist|deadline)\b",line):
            state,why="Rejected event","Not an active or completed event"
        elif not stamp:
            state,why="Attributed event","No reliable event date"
        elif age<0 or stamp>iso(page["retrieved"]):
            state,why="Rejected event","Future date or event after capture"
        elif age>limit:
            state,why="Historical event","Outside the configured window"
        elif not own or page["source"]!="extract" or not named:
            state,why="Attributed event","Needs employer confirmation in a direct extract"
        elif hiring and not re.search(r"(?i)jetzt bewerben|apply now|we are hiring|wir suchen|sucht ab sofort|is hiring",page["text"]):
            state,why="Attributed event","Confirm the vacancy is open"
        elif move and not hiring and not (re.search(r"(?i)büro|office|standort|niederlassung|arbeitsstätte",line) and
                                         re.search(r"(?i)eröffnet|umgezogen|bezogen|erweitert|opened|relocated|expanded|verlegt",line)):
            state,why="Attributed event","No completed workplace change"
        else:
            state,why="Current verified event","Dated employer statement"
        meaning={"Hiring":"Check whether the new role changes team attendance.",
                 "Office change":"Check how weekday meal coverage has changed.",
                 "Workplace policy":"Check how the change affects staff meal access."}[kind]
        yield fact(kind,state,page,line,scope=local or UNKNOWN,method="Dated event rule",
                   confidence="High" if state=="Current verified event" else "Limited",
                   employer=profile["name"] if state not in ("Detected clue","Rejected event") else UNKNOWN,
                   period=period,event_date=str(stamp) if stamp else None,age_days=age,window=limit,reason=why,interpretation=meaning)


def analyze(profile,cfg,today=None):
    today=today or date.today()
    domain=profile.get("domain",profile["id"])
    options={k:[] for k in (*REQUIRED,"meals","attendance")}
    for k,item in profile.get("prior",{}).items():
        if k in options:
            options[k].append(item.copy())
    detected=[]
    tables=[]
    seen=set()
    for page in profile["seeds"]:
        host=destination(page["url"])
        retrieved=iso(page.get("retrieved"))
        if not host or not retrieved or retrieved>today:
            continue
        text=page.get("title","")+" • "+page["text"]
        digest=(page["url"],page["source"],retrieved,page.get("published"),page.get("period"),
                page.get("edition"),sha256(text.encode()).digest())
        if digest in seen or HOSTILE.search(text):
            continue
        seen.add(digest)
        own=related(host,domain)
        direct=own and page["source"]=="extract"
        named=profile["name"].casefold() in text.casefold()
        short_name=re.sub(r"(?i)\s+(?:gmbh|ug|ag|kg|se)(?:\s+&.*)?$","",profile["name"])
        secondary=bool(len(short_name.split())>=2 and short_name.casefold() in page["title"].casefold()
                       and short_name.casefold() in page["text"].casefold())
        if not own and not named and not secondary:
            continue
        if BAD.search(text[:400]) or profile.get("ambiguous"):
            continue
        fresh=all(0<=(today-v).days<=365 for v in (retrieved,iso(page.get("published"))) if v)
        def add(k,value,quote,scope="Workplace",status="Verified",method="Employer extract",**detail):
            if not fresh and status in VALID:
                status="Historical"
            options[k].append(fact(value,status,page,quote,scope=scope,method=method,
                              confidence="High" if status=="Verified" else "Limited" if status=="Needs review" else "Moderate",**detail))
        if own and re.search(r"(?i)mitarbeit|beschäftigte|employees|headcount|people",text):
            for row in reading.table_rows(page,profile,cfg,direct,today):
                tables.append(row)
                if row["support"]:
                    add("workforce",str(row["count"]),row["excerpt"],method="Dated entity table",
                        lower=row["count"],upper=row["count"],city=row["site"],period=row["period"])
        if direct and named:
            add("website","https://"+domain+"/",page["title"],"Employer")
            if getattr(cfg,"program",None):
                for addr,town,context in reading.office_address(page,profile,cfg):
                    add("address",addr,context,city=town,method="Employer workplace directions")
            for addr,town,context,distance in address_claim(page,text,cfg):
                if getattr(cfg,"program",None) and re.search(
                        r"(?i)pressekontakt|rechnung|lieferadresse|unser kunde|ehemalig|veranstaltungsort|hotel|impressum|imprint|datenschutz|privacy",
                        context+" "+urlsplit(page["url"]).path):
                    continue
                if same_subject(context,profile):
                    add("address",addr,context,city=town,distance=distance)
        if not any(x["status"]=="Verified" for x in options["industry"]) and (named or secondary):
            for industry,rx in TAXONOMY:
                match=re.search(rx,text,re.I)
                if match and (own or (page["source"]=="extract" and location(text,cfg)
                                     and profile["name"].split()[0].casefold() in page["title"].casefold())):
                    add("industry",industry,text[max(match.start()-90,0):match.end()+100],"Employer",
                        "Verified" if direct else "Supported estimate","Activity taxonomy")
                    break
        if not own:
            # Secondary reporting can supply evidence for review, never a current verified event.
            if re.search(ROLE+"|"+MOVE,text,re.I):
                detected.extend(events_for(page,profile,cfg,today,False))
            if page["source"]!="extract" or not regional(page,profile,cfg):
                continue
        else:
            detected.extend(events_for(page,profile,cfg,today,True))
            if not direct:
                continue
            for label,quote in reading.aux_meals(page["text"]):
                if same_subject(quote,profile):
                    add("meals",label,quote,"Workplace" if at_site(quote,cfg) else "Employer",method="Auxiliary meal evidence")
        title_place=location(page["title"],cfg)
        imprint=same_imprint(profile,page,cfg,today)
        for line in parts(page["text"]):
            if not line or len(line)>1200 or not same_subject(line,profile):
                continue
            town=location(line,cfg)
            site=bool(town and at_site(line,cfg))
            if not own and (profile["name"].casefold() not in line.casefold()
                            or not re.search(r"(?i)beschäftigt|arbeiten|employs|work at",line)):
                continue
            if site and not EXCLUDE_SCALE.search(line):
                for m in STAFF.finditer(line):
                    if not reading.count_allowed(line,m):
                        continue
                    if (re.search(r"\d\s+$|more than\s+$|at least\s+$",line[:m.start()],re.I)
                            or not at_site(line[max(0,m.start()-96):m.end()+45],cfg)):
                        continue
                    lo=amount(m["lo"])
                    hi=amount(m["hi"] or m["lo"])
                    if not (0<lo<=hi<=200000) or re.search(r"(?i)\bmehr als|\bover |\bmindestens|<|>|\bunter ",line[:m.start()]):
                        continue
                    historical=bool(re.search(r"\b(?:19|20)\d{2}\b",line[:m.start()]+line[m.end():]) or
                                    re.search(r"(?i)\b(waren|beschäftigte damals|employed in|hatte)\b",line))
                    approx=bool(not own or m["hi"] or re.search(r"(?i)rund|etwa|circa|around|about|nearly|fast |knapp|ca\.",line))
                    add("workforce",f"{lo}–{hi}" if hi!=lo else ("≈" if approx else "")+str(lo),line,
                        status="Historical" if historical else "Supported estimate" if approx else "Verified",
                        method="Dated regional profile" if not own else "Site interval" if hi!=lo else "Explicit site count",
                        lower=lo,upper=hi,city=town)
            if not own:
                continue
            if site and re.search(r"(?i)regelmäßig vor ort|regularly on site|arbeiten täglich vor ort|on site every weekday",line):
                add("attendance","Regular attendance",line)
            for m in MEALS.finditer(line):
                quote=line[max(0,m.start()-92):m.end()+120]
                if re.search(r"(?i)nachbar|öffentliche kantine|public cafeteria|nearby|nebenan|gegenüber|"
                             r"no (?:lunch|meal) (?:subsidy|benefit)|kein\w* (?:essenszuschuss|mittagessen|verpflegung)|"
                             r"nicht unsere|\?|\bgeplant\b",quote):
                    continue
                if reading.FOOD.search(m[0]):
                    continue
                elif re.search(r"(?i)betriebseigenen kantine",quote) and title_place and re.search(r"(?i)umwelterklärung|environmental statement",page["title"]):
                    add("canteen","Confirmed canteen",quote,status="Historical",method="Site environmental statement")
                elif site and not re.search(r"(?i)plan|künftig|früher|ehemalig|kunde|\?|möchten|nicht bekannt|nearby|closed|geschlossen",quote):
                    if re.search(r"(?i)(?:keine|ohne|no|without (?:a )?)\s*(?:eigene |interne |staff )?(?:kantine|canteen|betriebsrestaurant|staff restaurant)",quote):
                        add("canteen","Confirmed absence",quote)
                    elif re.search(r"(?i)unsere|hauseigen|betriebseigen|betreiben|has a|our (?:staff|canteen)|wir haben eine",quote):
                        add("canteen","Confirmed canteen",quote)
            if ((imprint or named and (town or title_place)) and not re.search(r"(?i)bewerbung|recruit|sucht|wir suchen|we are hiring|vacancy|ehemalig|former|global",line)):
                for m in PERSON.finditer(line):
                    person=m["name"] or m["who"]
                    role=m["role"] or m["title"]
                    if not re.search(r"(?i)Team |Standort |Human Resources|Office Manager|Kontakt |Wir |Unser ",person):
                        add("buyer",person+" · "+role,m[0],scope="Employer",method="Imprint and address match" if imprint else "Explicit professional role",
                            corroboration=imprint,
                            person=person,role=role,employer=profile["name"],authority=False)
    if not any(f["status"] in VALID for f in options["address"]):
        options["address"].extend(reading.corroborated_address(profile,cfg,today))
    fields={}
    for k,claims in options.items():
        valid=[x for x in claims if x["status"] in VALID]
        valid.sort(key=lambda x:x["status"]!="Verified")
        if k=="buyer" and getattr(cfg,"plan",None):
            from .intelligence import PERSONAS
            interests=[cfg.persona]+cfg.plan.buyers
            def role_order(x):
                return next((i for i,role in enumerate(interests) if re.search(
                    PERSONAS[role],x.get("role",""),re.I)),len(interests))
            valid.sort(key=role_order)
        selected=next((x for x in claims if x["status"]=="Conflicting"),
                      next(iter(valid),claims[0] if claims else fact()))
        if k in ("workforce","address","canteen") and len({re.sub(r"\W+","",re.sub(r"(?i)\b(?:"+"|".join(re.escape(c) for c in cities(cfg.city))+r")\b",cfg.city,x["value"]).casefold().replace("strasse","str")) for x in valid})>1:
            selected=dict(selected,status="Conflicting",confidence="Limited")
        fields[k]=selected
    # Prefer the highest lifecycle for duplicated syndications. Keep at most one award per family.
    unique={}
    order=["Current verified event","Historical event","Attributed event","Detected clue","Rejected event"]
    for signal in sorted(detected,key=lambda e:(order.index(e["status"]),e["url"])):
        ident=(signal["value"],signal["event_date"],signal["scope"],signal["employer"])
        unique.setdefault(ident,signal)
    tables=list({(r['url'],r['entity'],r['count'],r['site'],r['period']):r for r in tables}.values())
    return dict(fields=fields,staff_rows=tables[:40],observations={k:v[:12] for k,v in options.items() if v},
                signals=list(unique.values())[:32],captures=len(seen),as_of=today.isoformat())
