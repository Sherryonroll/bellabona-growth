"""Scoped claim proposals. The import layer separately validates previous field decisions."""
from datetime import date
import re
from urllib.parse import urlsplit
from . import lead_facts as facts
from .evidence import HOSTILE

NUM=r"(?:[1-9]\d{0,2}(?:[., ]\d{3})+(?:[1-9](?=\b))?|[1-9]\d{0,5})"
WORK=r"(?:[Mm]itarbeit(?:er|end)\w*(?:[*:/_-]?[Ii]nnen)?|[Bb]eschäftigt\w*|[Kk]olleg(?:en|innen|[*:]innen)|[Ee]mployees?|[Cc]olleagues?|[Ss]taff(?: members)?|[Bb]elegschaft|[Ww]orkers|[Mm]enschen|[Pp]ersonen|[Ff][Tt][Ee]s?|[Vv]ollzeitäquivalente)"
QTY=r"(?:rund|circa|etwa|ca\.?|knapp|fast|über|mehr als|mindestens|zwischen|approximately|about|around|nearly|more than|over|at least|bis zu|up to)"
COUNT=re.compile(rf"(?<![\d.,])(?:(?P<qual>{QTY})\s+)?(?P<n>{NUM})(?:\s*(?:–|—|-|bis|und|to|and)\s*(?P<end>{NUM}))?(?:[¹²³⁴⁵⁶⁷⁸⁹*]|\s+\d(?=\s+\D))?\s+(?P<unit>{WORK})\b",re.I)
BACK=re.compile(rf"(?:Anzahl (?:der )?Mitarbeit\w*|Belegschaft|employees at site|Mitarbeiterzahl|Beschäftigtenzahl)\s*[:|]?\s*(?:(?P<qual>{QTY})\s+)?(?P<n>{NUM})\b",re.I)
MONTHS=["januar","februar","märz","april","mai","juni","juli","august","september","oktober","november","dezember"]
DATES=re.compile(r"(?<!\d)(?:([0123]?\d)\.\s*(0?[1-9]|1[0-2]|"+"|".join(MONTHS)+r")\.?\s*(20[0-3]\d)|(20[0-3]\d)-(\d\d)-(\d\d))(?!\d)",re.I)
LOCAL=r"standort|niederlassung|zentrale|hauptsitz|hauptverwaltung|werk\b|werkstatt|werk süd|büro|headquarters|location|office|site|factory|plant|sitz in"
GROUP=r"weltweit|konzern|group[- ]wide|globally|internationally|worldwide|europaweit|deutschlandweit|gesamte[nr]? (?:gruppe|unternehmen)|in \d+ (?:ländern|countries)|unternehmensgruppe"
MULTI=r"(?:\d+|mehreren|verschiedenen|weiteren|allen|beiden|other|multiple|several|additional|unseren) (?:\w+ ){0,2}(?:Standorte|Locations|sites|Niederlassungen|Werken|Büros)|in der Region|regional insgesamt|standortübergreifend|über .{0,15} Standorte"
SINGLE=r"(?:an )?unsere[mn] einzigen (?:standort|sitz)|einziger (?:standort|firmensitz)|sole site|only site|nur einen standort"
EXCLUDE=r"besucher|auszubildende|kunden von|unserer kunden|drittunternehmen|pro tag|täglich .*gäste|aussteller|veranstaltung|messebesucher|projektteam|als dienstleister für"
def normalized(s):
    return re.sub(r"(?i)\b(Mit|Be|An)-\s+(?=arbeiter|schäftigte|zahl)",r"\1"," ".join(s.replace("\u00ad","").replace("\u200b","").split()))

def integer(text):
    v=re.sub(r"[ .,]","",text)
    if re.search(r"[ .,]\d{4}$",text):v=v[:-1]
    return int(v)

def numbers(text):
    values=[]
    text=normalized(text)
    for pat in [COUNT,BACK]:
        for m in pat.finditer(text):
            v=integer(m["n"])
            if v<2 or (1900<=v<=2099 and m["n"].isdecimal()) or v>500000:continue
            end=m.groupdict().get("end")
            high=integer(end) if end else v
            if high<v or high>500000:continue
            q=(m["qual"] or "").lower()
            low=v
            if q in ("über","mehr als","more than","over"):low=v+1;high=None
            if q in ("mindestens","at least"):high=None
            if q in ("bis zu","up to"):low=0
            values.append(dict(number=v,lower=low,upper=high,wording=m[0],qualifier=q,
                               left=m.start(),right=m.end()))
    return sorted(values,key=lambda v:v["left"])

def parse_date(s):
    for m in DATES.finditer(s):
        d,mo,y,iy,im,iday=m.groups()
        try:
            if iy:return date(int(iy),int(im),int(iday))
            return date(int(y),int(mo) if mo.isdecimal() else MONTHS.index(mo.lower())+1,int(d))
        except (ValueError,TypeError):continue

def owner(url,domain):
    host=urlsplit(url).hostname or ""
    return host==domain or host.endswith("."+domain)

def is_here(text,town):
    pat=re.escape(town)
    if town in ("Nürnberg","Nuremberg"):pat=r"N(?:ü|ue)rnberg|Nuremberg"
    return bool(re.search(r"\b(?:"+pat+r")(?:er)?\b",text,re.I))

def workforce_scope(line,town,own=True):
    match=lambda s:re.search(s,line,re.I)
    if match(r"\bFTEs?\b|Vollzeitäquivalent"):return "Full-time equivalents"
    if match(r"platz für|kapazität|capacity|seats|schreibtisch|space for|flächen für"):return "Building capacity"
    if match(r"geplant|zukünftig|vorgesehen|sollen|will employ|will accommodate|künftig|ziehen an|neue arbeitsplätze|bis zu|up to"):return "Projected"
    if match(GROUP):return "Group"
    if match(MULTI+r"|(?:weitere[nr]?|\d+|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn) (?:Produktions)?standorte") or re.search(
        r"\bin [A-ZÄÖÜ][a-zäöüß-]+ (?:und|and) [A-ZÄÖÜ][a-zäöüß-]+\b",line):return "Regional or multiple sites"
    if match(EXCLUDE):return "Other population"
    if not is_here(line,town):return "Organization"
    if own and match(SINGLE):return "Single-site estimate"
    if match(r"regelmäßig vor ort|täglich vor ort|attend regularly|on site daily"):return "Regular attendance"
    if match(LOCAL+r"|in .{0,16} arbeiten|beschäftigt in|(?:employee|mitarbeiter)\w* (?:und Mitarbeiter )?in |am sitz|employed in|employs"):return "Workplace"
    return "Organization"

def timeline(page,txt,today):
    posted=facts.iso(page.get("published"))
    if posted and posted<=today:return posted
    if re.search(r"press|presse|news|aktuell|bekanntmachung|meldung|mitteilung|\.pdf|bericht|regier|bayern\.de|/jobs/|/stellen|karriere",page["url"]+" "+page.get("title",""),re.I):
        return parse_date(txt[:3400])

def hint(q,k,value,excerpt,scope,method,stamp=None,**detail):
    return dict(facts.fact(value,"Needs review",q,excerpt,scope=scope,method=method,confidence="Moderate",
        observation_date=stamp.isoformat() if stamp else None,origin=q.get("origin","Retained"),transport=q.get("method","Retained extract"),**detail),field=k)

def staffing(page,town,today,own=True):
    t=normalized(page["text"])
    stamp=timeline(page,t,today)
    for n in numbers(t):
        a,b=n["left"],n["right"]
        before=t[max(a-120,0):a]
        after=t[b:b+98]
        clip=before+t[a:b]+after
        clause=re.split(r"(?<=[.!?])\s+| • ",before)[-1]+t[a:b]+re.split(r"(?<=[.!?])\s+| • ",after)[0]
        if re.search(r"^\s*(?:und Mitarbeiter in |in |am )",after,re.I) or is_here(clause,town):scope=workforce_scope(clause,town,own)
        else:scope=workforce_scope(clip,town,own)
        if re.search(r"hier arbeiten",before[-25:],re.I) and re.search("zentrale",after,re.I):
            scope=workforce_scope(clip,town,own)
        if re.search(MULTI+r"|an (?:zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn) (?:Produktions)?standorte",after[:61],re.I):scope="Regional or multiple sites"
        if re.search(r"\b\d+ (?:other |weitere[nr]? )?(?:locations|standorte|sites)",clip,re.I):scope="Regional or multiple sites"
        day=stamp
        tail=t[b:b+2000].split("[Page ")[0]
        note=re.search(r"(?:\b1\s+)?(?:Stand|Stichtag)\s*:?\s*(\d{1,2}\.\d{1,2}\.20\d\d)(?:,\s*(?:incl\.|inkl\.|einschließlich)\s*(?:Leiharbeit\w*|Zeitarbeit\w*))?",tail,re.I)
        if note and (re.search(r"\d\s*1\s+Mitarbeit|¹|1\s*$",n["wording"]) or "Stand" in after):
            day=parse_date(note[1])
            clip=clip[:210]+" … "+note[0]
        temp=bool(re.search("Leiharbeiter|Zeitarbeitskräft|temporary staff",clip,re.I))
        hist=bool(day and (today-day).days>365 or re.search(r"(?<!\d)(?:19\d\d|20[01]\d|202[0-4])(?!\d)",clause))
        lo,hi=n['lower'],n['upper']
        value=(("≥"+f"{lo:,}") if hi is None else f"≤{hi:,}" if not lo else f"{lo:,}–{hi:,}" if hi!=lo else
               ("≈" if n['qualifier'] else "")+f"{lo:,}")
        yield hint(page,"workforce",value,clip,scope,"Staff count with local context",day,lower=lo,upper=hi,
                   approximate=bool(n['qualifier']),temporary=temp,historical=hist,wording=n["wording"],city=town)

def combine(observations):
    """Only independent, close estimates for the same site and scope can form a band."""
    values=[v for v in observations if v["scope"] in ("Workplace","Single-site estimate") and
        not v.get("historical") and v["lower"]>0]
    if not values:return facts.fact()
    low=min(v['lower'] for v in values)
    high=max((v["upper"] or v["lower"]) for v in values)
    first=values[0]
    if len({v["city"] for v in values})!=1 or high>low*1.15 or (
        low!=high and len(values)>1 and not all(v.get("approximate") for v in values)):
        return dict(first,status="Conflicting",confidence="Limited")
    if len({v["url"] for v in values})>1 and high>low and all(v["upper"] is not None for v in values):
        return dict(first,value=f"≈{low:,}–{high:,}",status="Supported estimate",confidence="Moderate",lower=low,upper=high,
                    method="Approximate band from differing site statements",support=[v["ref"] for v in values])
    return dict(first,status="Supported estimate")

MEAL=r"\b(?:[Bb]etriebs[- ]?kantine|kantine|personalrestaurant|betriebsrestaurant|werksrestaurant|mitarbeiterrestaurant|mitarbeiterkantine|essenszuschuss|verpflegungszuschuss|essensmarken|essensgutschein|mittagstisch|mittagessen|mitarbeiterverpflegung|lunch lounge|shared lunch|lunch benefits?|staff restaurant|cafeteria|meal (?:allowance|voucher|subsidy)|canteen|catering|kantinenessen|küche|kitchen|employee dining|bezuschusstes Mittagessen|gemeinsames Mittagessen|gemeinsam zu essen)\b"
BREAKS=r"einmalig|weihnacht|veranstaltung|sommerfest|teamevent|event catering|team.event|onboarding|grillfest|ersten (?:arbeits)?tag|welcome lunch"
SITES=r"kantine|restaurant|cafeteria|canteen"
def meal_kind(word,clip):
    match=lambda s:re.search(s,clip,re.I)
    if match(BREAKS) and not re.search(SITES,word,re.I):return ["Occasional meal"]
    if match(r"öffentlich|öffentliche|umgebung|restaurants? in der Nähe|beim kunden|für kunden|für unsere gäste|open to the public|catering für|cateringunternehmen|für ihre Veranstaltung|küchenhilfe|kantinenmitarbeiter|restaurantleiter|Referenzprojekt"):return []
    results=[]
    if re.search(SITES,word,re.I) or re.search("betriebseigene[s]? Restaurant",clip,re.I):
        if match(r"(?:keine|ohne|no|does not have (?:a )?)(?:\s+(?:eigene|betriebliche|on.site))?\s+(?:betriebskantine|kantine|betriebsrestaurant|canteen|cafeteria)"):
            return ["Confirmed absence"]
        if match(r"nicht|keine|ohne |no |closed|geschloss|geplant|zukünftig"):return []
        results.append("Confirmed canteen")
    if match(r"essens(?:mark|gutschein|zuschuss)|verpflegungszuschuss|meal (?:allowance|voucher|subsid)|(?:zuschuss|bezuschus|subvention|subsid).{0,26}(?:essen|kantine|restaurant|cafeteria|canteen|lunch)|(?:kantine|verpflegung|mittagessen).{0,16}(?:zuschuss|bezuschus)") and not re.search("kitchen|küche",word,re.I):results.append("Subsidy")
    if re.search(r"supports lunch.{0,100}with a daily allowance",clip,re.I):results.append("Subsidy")
    if re.search("kitchen|küche",word,re.I):results.append("Kitchen")
    if match(r"lunch lounge|gemeinsam\w* (?:zu essen|mittagessen)|shared lunch") and match(r"regel|woche|mittagspause|täglich|often|daily|weekly|meeting|jeden|treffen"):
        results.append("Shared lunch routine")
    if match(r"extern\w* (?:catering|dienstleister|anbieter)|cateringpartner|betriebsgastronomie durch|catering[- ]vertrag|caterer "):
        results.append("External catering")
    if not results and match(r"täglich|wöchentlich|jeden (?:tag|montag|dienstag)|regelmäßig|every day|weekly|daily"):results.append("Recurring meal")
    return results

def meals(page,town,today):
    t=normalized(page["text"])
    day=timeline(page,t,today)
    for m in re.finditer(r"Versorgung erfolgt direkt.{0,132}Werksgelände "+re.escape(town)+r"\b",t,re.I):
        clip=t[max(0,m.start()-120):m.end()+68]
        if re.search(r"Verpflegung|Gastronomie|Casino|Catering",clip,re.I):
            yield hint(page,"meals","On-site catering",clip,"Workplace","Named premises in food service coverage",day,
                       historical=bool(day and (today-day).days>365))
    for m in re.finditer(MEAL+"|betriebseigene[s]? Restaurant",t,re.I):
        clip=t[max(0,m.start()-110):m.end()+88]
        clause=re.split(r"[.!?] | • ",t[max(0,m.start()-130):m.start()])[-1]+m[0]+re.split(r"[.!?] | • ",t[m.end():m.end()+65])[0]
        scope="Workplace" if is_here(clause,town) else "Employer"
        if re.search(r"\bin (?:München|Stuttgart|Frankfurt|Hamburg|Berlin|Köln|Düsseldorf|Dresden|Leipzig|Fürth|Erlangen|Nürnberg)\b",clause,re.I) and not is_here(clause,town):continue
        if "supports lunch" in clip:clip=clip.split("In addition")[0].strip()
        for label in meal_kind(m[0],clip):
            yield hint(page,"canteen" if label.startswith("Confirmed") else "meals",label,clip,scope,"Published meal wording",day,
                       historical=bool(day and (today-day).days>365))

JOB=r"(?:Head of (?:Human Resources|HR|People(?: & Culture)?|Finance|Operations|Facilities|Workplace|Procurement)|HR (?:Manager(?:in)?|Business Partner(?:in)?|Director)|People & Culture Manager|(?:Office|Facility|Workplace|Finance|Operations|Human Resources) Manager(?:in)?|Personal(?:chef(?:in)?|leitung|leiter(?:in)?)|Leit(?:ung|er(?:in)?) (?:Personal(?:wesen)?|Human Resources|People & Culture|Finanzen|Einkauf|HR)|Standortleiter(?:in)?|Niederlassungsleiter(?:in)?|Geschäftsführer(?:in)?|Geschäftsführung|Managing Director|CFO|CEO|Chief Financial Officer|Geschäftsführender Gesellschafter|Group HR Director)"
NAME=r"[A-ZÄÖÜ][a-zà-öø-ÿäöüß-]{1,25}(?: (?:van |von |de |zu )?[A-ZÄÖÜ][a-zà-öø-ÿäöüß-]{1,30})"
PRO=re.compile(rf"(?<![\w-])(?:(?P<person>{NAME})(?:\s*[•,:|–-]\s*|\s+)(?P<role>{JOB})|(?P<title>{JOB})(?:\s*[•,:|–-]\s*|\s+)(?:Dr\. )?(?P<who>{NAME}))\b")
BAD_PERSON=r"\b(?:Google|Maps|Homecare|Holding|Service|Personal|Unsere?|Kontakt|Telefon|Adresse|Team|Impressum|Mehr|Leiter|Unternehmen|Deutschland|Gruppe|Leitung|GmbH|Weitere|Mail|Mitarbeiter|Medienhaus|Standort|Navigation|Über|Zur|Als|Der|Die|Das|Wir|Bei|Ihr|Ihre|Von|Und|Karriere|Human|Recruiting|Geschäftsführung|Information|Profil|Zurück|Kontaktieren|Informationen|Vorteile|Ihre|Management|Direkt|Jobs|Unsere|Gesellschaft|Umsatzsteuer|Unternehmensgruppe|Personalabteilung)\b"
def professional(page,town,today,entity):
    t=normalized(page["text"])
    day=timeline(page,t,today)
    if re.search(r"/kund|referenz|case-stud|testimonial|erfolgsgeschichte|/merchants/|/blog/|interview",page["url"],re.I):return
    for m in PRO.finditer(t):
        person=m["person"] or m["who"]
        role=m["role"] or m["title"]
        span=t[max(0,m.start()-94):m.end()+95]
        tail=t[m.end():m.end()+58]
        if re.search(BAD_PERSON+r"|\b(?:Herr|Frau|Dr|Danke|Telefonnummer|Kunden|Weitere|Cookie|Support|Hilfe|Aktuelles|Webseite|Office|Sales|Lohn|Personalwesen|Motion|Managementsysteme)\b",person) or is_here(person,town):continue
        if re.search("lorem ipsum|small river named Duden|placeholder|Musterfrau|Mustermann",span,re.I):continue
        prefix=t[max(0,m.start()-110):m.start()]
        previous=re.split(r"[•|]",prefix.strip(" •|"))[-1]
        if re.search(r"\b(?:GmbH|AG|SE|KG|Ltd\.?)\s*$",previous) and compact(entity) not in compact(previous):continue
        if re.search(r"vorstandsvorsitzender|beiratsvorsitzender|verwaltungsratsvorsitzender",prefix[-45:],re.I):continue
        other=re.match(r"^\s*(?:in |am Standort |für )?(Hamburg|München|Stuttgart|Frankfurt|Offenburg|Köln|Berlin|Leipzig|Düsseldorf|Mannheim|Bochum|Nürnberg|Erlangen|Fürth)\b",tail)
        if other and not is_here(other[1],town):continue
        if re.search(r"suchen|vacancy|wir sprachen|ehemalig|former|zitat|werkstudent|als gast|bewerbungsverfahren|zurück|wird neue|wechselt|nachfolger|abgelöst|neu geschaff|testimonial|kundenstimme|kommentiert|m/w/d",span,re.I):continue
        if re.search(r"^\s+(?:der|von|bei|of)\s+",tail,re.I) and entity.casefold() not in tail.casefold():continue
        if re.search(r"\b(?:Hamburg|München|Stuttgart|Frankfurt|Offenburg|Köln|Berlin|Leipzig|Düsseldorf|Mannheim|Bochum)\b",span) and not is_here(span,town):continue
        local=is_here(span,town)
        if re.search(r"Standort|Niederlassung",role) and not local:continue
        category="Management referral" if re.search("Geschäftsführ|Managing Director|CEO",role) else (
            "Local management" if re.search(r"Standort|Niederlassung",role) else "Functional professional")
        if re.search(r"global|corporate|group hr",span,re.I):category="Corporate professional"
        if re.search(r"recruit|bewerbung|/jobs/|/stellen/",span+" "+page["url"],re.I):category="Recruitment contact"
        if day and (today-day).days>365:category="Historical professional"
        yield hint(page,"buyer",person+" · "+role,span,"Workplace" if local else "Employer","Public role association",day,
                   person=person,role=role,employer=entity,authority=False,kind=category,historical=category=="Historical professional")

INDUSTRIES=[
    ("Industrial supplies",r"Bereichen Kleben, Schleifen und Arbeitsschutz|Produkte aus dem Bereich Kleben, Schleifen und Arbeitsschutz"),
    ("Diversified industrial technology",r"Produktprogramm umfasst unterschiedliche Geschäftsfelder in verschiedenen industriellen Branchen"),
    ("Parking and access systems",r"Parklösungen|wir planen.{0,65}Parkschranke"),
    ("Optics and eyewear",r"Brillen Als deutsches Traditionsunternehmen|Brillen entdecken Sehhilfen"),
    ("Software and technology",r"Implementierung von individuellen Webapplikationen"),
    ("Banking",r"Bankdienstleistungen|Filiale .{0,30}Adresse der Filiale|Banking für Privatkunden"),
    ("Industrial valves",r"Armaturen-hersteller|Produktion Einbaugarnituren|Armaturen für (?:die |den )?(?:Wasser|Abwasser)"),
    ("Environmental engineering",r"im Bereich Umweltschutz tätiges Ingenieurbüro"),
    ("Software and technology",r"entwickeln individuelle Softwarelösungen|engineering und IT|engineering- und IT|entwickeln .{0,15}Webanwendungen"),
    ("Electrical engineering",r"Elektrotechnik|Schaltanlagenbau|Elektroinstallation"),
    ("Confectionery manufacturing",r"Herstellung unserer Schokoladenmasse|Süßwarenhersteller"),
    ("Vehicle bodywork and repair",r"Reparatur von Nutzfahrzeugen|im Nutzfahrzeugbereich"),
    ("Industrial motors and drives",r"Elektromotoren aus|Elektromotorenhersteller"),
    ("Industrial motors and drives",r"(?:Anbieter|Hersteller|führendes Unternehmen) (?:von|für) (?:Elektromotoren|Antriebssystemen)|motor and drive manufacturer"),
    ("Engineering",r"Ingenieur(?:büro|gesellschaft)|engineering services|ingenieurleistungen"),
    ("Automation and electrical engineering",r"Automatisierungstechnik|Steuerungstechnik|Elektroanlagenbau"),
    ("Software and technology",r"Softwareentwicklung|Softwarehersteller|IT-Systemhaus|Softwareunternehmen|IT-Dienstleister|IT-Dienstleistungen|Digitalagentur"),
    ("Professional services",r"Rechtsanwalt[s]?gesellschaft|Rechtsanwalts|Wirtschaftsprüfung|Steuerberatung|Unternehmensberatung"),
    ("Building services",r"Abrechnung von (?:Heiz|Wasser)|Energiedienstleister"),
    ("Electronics",r"Elektronikfertigung|Elektronikdienstleister|Elektronikentwicklung"),
    ("Logistics",r"Logistikdienstleister|Spedition und Logistik|Spedition für"),
    ("Confectionery manufacturing",r"Hersteller.{0,66}Schokolad|Schokoladenhersteller|Schokoladenproduktion"),
    ("Manufacturing and equipment",r"Hersteller.{0,45}(?:Fahrzeug|Armaturen|Optik|Maschinen)|Fahrzeugbau|Nutzfahrzeugservice"),
    ("Financial services",r"Kreditinstitut|Geschäftsbank|Finanzdienstleister"),
    ("Industrial services",r"Facility Management|Komplettanbieter.{0,34}Elektrotechnik|technische Gebäudeausrüstung"),
]
def activity(page,entity):
    t=normalized(page["title"]+" • "+page["text"])
    for value,pat in INDUSTRIES:
        for m in re.finditer(pat,t,re.I):
            clip=t[max(0,m.start()-101):m.end()+91]
            if re.search(r"kundenprojekt|unsere kunden|auftraggeber|unser kunde|referenzprojekt|branchen:|kunden aus|für unsere kunden suchen|projektpartner|übernahme von",clip,re.I):continue
            if re.search(r"\b(?:wir|unser\w*|als|entwickeln|hersteller|ist|unternehmen|gesellschaft|Handelsunternehmen)\b",clip,re.I) or entity.lower() in clip.lower() or entity.split()[0].casefold() in clip.casefold():
                yield hint(page,"industry",value,clip,"Employer","Own business description")
                break

EVENTS=[
    ("Production withdrawal","negative",r"Produktion am Standort .{0,80}(?:eingestellt|beendet)|production at .{0,60}will cease"),
    ("Closure","negative",r"schließt .{0,55}Standort|Büro.{0,45}geschlossen|Standortaufgabe|site closure|Betrieb wird eingestellt|Betriebsschließung"),
    ("Relocation out","negative",r"(?:umzug|umzüge|verlegung|ziehen|wechseln).{0,100}(?:aus |vom |nach |ziehen an)|ziehen (?:an|nach) |zieht (?:von|aus) "),
    ("Reduction","negative",r"stellenabbau|personalabbau|abbau von .{0,18}stellen|stellen (?:weg|abgebaut)|reduziert .{0,15}belegschaft"),
    ("Consolidation","negative",r"Standorte (?:zusammenlegen|bündeln)|standortkonsolidierung"),
    ("Supplier commitment","caution",r"cateringvertrag|vergabebekanntmachung|vertrag.{0,32}betriebsrestaurant"),
    ("Relocation in","positive",r"(?:verlegt|zieht|ziehen).{0,70}(?:Büro|Firmensitz|Standort|Zentrale|Headquarters).{0,34}nach "),
    ("Office opening","positive",r"neues? (?:Büro|Office|Niederlassung).{0,60}eröffnet|eröffnet.{0,60}(?:Standort|Büro|Niederlassung)|new office opened"),
    ("Expansion","positive",r"erweitert .{0,48}(?:Büro|Werk|Standort)|neue Arbeitsplätze geschaffen|office expansion"),
    ("Workforce growth","positive",r"belegschaft (?:ist )?gewachsen|Mitarbeiterzahl .{0,26}gestiegen"),
    ("Hiring","positive",r"(?:Office Manager|HR Manager|Personalreferent|Facility Manager|Workplace Manager|Personalsachbearbeiter)\w*.{0,52}(?:m/w/d|bewerben|gesucht|apply now)"),
    ("New benefit","positive",r"ab sofort .{0,55}(?:zuschuss|benefit|mittagessen)|führt .{0,55}(?:zuschuss|jobticket|verpflegung).{0,20} ein"),
    ("Meal coverage change","positive",r"neues? (?:betriebsrestaurant|kantine)|kantine .{0,40}wiedereröffnet")]
def events(q,town,site,today):
    t=normalized(q["text"])
    stamp=timeline(q,t,today) or parse_date(t[:480])
    if not stamp or stamp>today:return
    direction_tag=re.findall(r"\b(?:Nürnberg|Nuremberg|Erlangen|Fürth|Leipzig)-([A-ZÄÖÜ]\w+)",site)
    for label,direction,pat in EVENTS:
        for m in re.finditer(pat,t,re.I):
            clip=t[max(0,m.start()-142):m.end()+114]
            if not is_here(clip,town) and not any(x in clip for x in direction_tag):continue
            if direction=="negative" and direction_tag and not any(x in clip for x in direction_tag):continue
            if label=="Closure":
                which=re.search(r"(?:Büro|Standort) in ([A-ZÄÖÜ][a-zäöüß-]+)\b",m[0])
                if which and not is_here(which[1],town):continue
            if direction=="positive" and re.search(r"geschlossen|verlassen|Stellenabbau|sollen|geplant|früher|in der Vergangenheit",clip,re.I):continue
            if label=="Relocation in" and not is_here(t[m.end():m.end()+25],town):continue
            if label=="Relocation out":
                if re.search(r"\bnach "+re.escape(town)+r"\b",clip,re.I):continue
                before=t[max(0,m.start()-128):m.start()]
                if not (is_here(before,town) or re.search(r"(?:aus|von|vom Standort) "+re.escape(town),clip,re.I)):continue
            age=(today-stamp).days
            window=60 if label=="Hiring" else 365
            yield hint(q,"event",label,clip,"Workplace","Dated workplace evidence",stamp,
                       event_date=stamp.isoformat(),direction=direction,age_days=age,window=window,
                       historical=age>window,city=town)
            break

def compact(s):
    return re.sub(r"[^\w]","",re.sub(r"\([A-Z]{2,6}\)","",s).casefold().replace("strasse","str"))

def site_tables(page,town,today,entity,address):
    """Match the named legal row, never a sum across colocated payrolls."""
    if not address or "," not in address:return
    t=normalized(page["text"])
    street=address.partition(",")[0]
    address_hit=re.search(re.escape(compact(street))+r"(?!\d)",compact(t))
    if not address_hit or compact(entity) not in compact(t):return
    issued=re.search(r"(?:Stand|Stand vom|Stichtag)\s*:?\s*\d\d?\.\d\d?\.20\d\d",t[:1800],re.I)
    day=parse_date(issued[0]) if issued else None
    if day and day>today:return
    for m in re.finditer(r"Mitarbeitende(?: [\w-]{1,14}){0,6}\s*\|((?:\s*[\d.,]{1,7}\s*\([^()]{2,89}\)){1,6})",t):
        for part in re.finditer(r"([\d.,]{1,7})\s*\(([^()]+)\)",m[1]):
            if compact(part[2])!=compact(entity):continue
            n=integer(part[1])
            if not 1<n<500000:continue
            yield hint(page,"workforce","≈"+f"{n:,}",(issued[0]+" · " if issued else "")+street+" · "+m[0],
                       "Workplace","Dated statement · single payroll at shared site" if day else "Named site payroll",day,
                       lower=n,upper=n,approximate=True,temporary=None,historical=bool(day and (today-day).days>365),
                       wording=part[0],city=town)
    if compact(address) not in compact(t.replace("PLZ / Ort","")):return
    for m in re.finditer(rf"({NUM})\s+Beschäftigte \(Standort\)",t):
        if compact(entity) not in compact(t[max(0,m.start()-280):m.start()]):continue
        n=integer(m[1])
        if n<2 or 1900<=n<=2099:continue
        yield hint(page,"workforce","≈"+f"{n:,}",t[max(0,m.start()-147):m.end()]+" · "+address,
                   "Workplace","Site directory · legal entity and street matched",day,
                   lower=n,upper=n,approximate=True,temporary=None,historical=bool(day and (today-day).days>365),
                   wording=m[0],city=town)

def leadership(page,day,company):
    """Match narrative board responsibilities without equating them to site authority."""
    text=normalized(page["text"])
    if not re.search(r"/(?:organe|management|geschaeftsfuehrung|leadership|vorstand|leitung|unternehmen/team)",page["url"]):return
    patterns=[
        rf"(?P<who>{NAME}) Als (?P<role>{JOB}) der (?P<firm>[\w&-]+) verantwortet (?P=who)",
        rf"(?P<who>{NAME}) ist seit .{{0,42}}(?P<role>Mitglied des Vorstands) und verantwortet .{{0,144}}(?:Personal|Einkauf|Finanzen|Operations)\b",
    ]
    for pattern in patterns:
        for m in re.finditer(pattern,text):
            if re.search(BAD_PERSON,m["who"]):continue
            if m.groupdict().get("firm",company.split()[0]).casefold()!=company.split()[0].casefold():continue
            when=timeline(page,text,day)
            if when and (day-when).days>365:continue
            kind="Management referral" if m["role"].startswith("Geschäftsführ") else "Corporate professional"
            yield hint(page,"buyer",m["who"]+" · "+m["role"],m[0],"Employer","Board remit on official site",when,
                       person=m["who"],role=m["role"],employer=company,authority=False,kind=kind,historical=False)

def vacancy(q,town,today,entity):
    """Only dated, still open employer advertisements mirrored by visible text."""
    text=normalized(q["text"])
    if re.search(r"abgelaufen|nicht mehr verfügbar|nicht mehr ausgeschrieben|expired|no longer available",text,re.I):return
    for job in q.get("job_metadata",[]):
        stamp=parse_date(job.get("datePosted",""))
        expiry=parse_date(job.get("validThrough",""))
        if not stamp or stamp>today or expiry and expiry<today:continue
        if normalized(job.get("employer","")).casefold()!=normalized(entity).casefold():continue
        title=normalized(job.get("title",""))
        if not re.search(r"\b(?:Büro|Office|HR|Personal|People|Operations|Facility|Workplace|Einkauf|Procurement|Kantine)",title,re.I):continue
        for m in re.finditer(re.escape(title),text,re.I):
            clip=text[max(0,m.start()-36):m.end()+149]
            if not is_here(clip,town) or not re.search(r"jetzt bewerben|apply now|bewerbung|gesucht",clip,re.I):continue
            age=(today-stamp).days
            yield hint(q,"event","Hiring",clip,"Workplace","Employer vacancy and posting date",stamp,
                       event_date=stamp.isoformat(),direction="positive",age_days=age,window=60,
                       historical=age>60,city=town,job_title=title,valid_until=job.get("validThrough"))
            break
