"""Evidence scoped to a corporate identity and one operating site."""
from datetime import date
from functools import lru_cache
import re
from urllib.parse import urlsplit

from . import lead_facts as facts, area_market as geo
from .subjects import key
from .provider import destination,clean
from .evidence import HOSTILE
from .lead_facts import VALID,UNKNOWN,iso,fact,amount,FULL_NAME
from .lead_reading import STAFF

LEGAL=r"(?:[gG]?GmbH(?:\s*&\s*Co\.?\s*(?:KG|KGaA))?|AG(?: & Co\. KGaA)?|KGaA|SE|KG|eG|UG|Ltd\.?|GmbH)"
ENTITY=re.compile(r"\b"+LEGAL+r"\b")
STREET=re.compile(r"(?<![\w-])(?P<road>(?:[\wÄÖÜäöüß.-]{2,36}[- ]){0,3}[\wäöüß-]{0,48}(?:straße|strasse|str\.?|weg|platz|ring|allee|park|gasse|damm|markt|ufer|graben|feld|höhe|steig|bogen|berg|hof|brücke|tor|hain|wall|grund|garten|land|rain|anger|bach|hang|zeile|gärten|gründe|wiesen|tal|au|hafen)|(?:am|im|an der|auf der|in der|zum)\s+[\w.-]+(?:\s+[\w.-]+)?)"
    r"[\s|•,]+(?P<number>\d{1,4}(?:\s?[a-z](?![-\w]))?(?:\s?[-–/]\s?\d{1,4}[a-z]?)?)[,;|•\s]+(?:D[- ]?)?(?P<postal>\d{5})\s+",re.I)
SITE=r"(?:\bstandort(?:e|en|leitung)?\b|niederlassung|büro|büros|zentrale|betriebsgelände|standorten|hauptsitz|firmensitz|regionalzentrum|logistikzentrum|service.center|filiale|anfahrt|arbeiten bei|werk\b|geschäftsstelle|produktion|öffnungszeiten|arbeitsort|arbeitsplatz|geschäftszeiten|headquarters|workplace|office|place of work|branch|directions|our location|factory|head office)"
NOTSITE=r"kund(?:e|en|in)\b|für unseren|auftragg[e]ber|pressekontakt|mieter:|unser partner|hotel\b|impressum|datenschutz|imprint|privacy|eingetragener sitz|postfach|rechnung|veranstaltungsort|seminar|messestand|schulungsort|ehemalig|ehemals|früher|vormals|vorher|geschlossen|registered office|former office|anzeige für"
ACTIVITY=[
("Software and technology",r"it[- ](?:dienstleister|dienstleistungen|beratungshaus|systemhaus|lösungen|consultancy|service provider)|Software(?:hersteller|unternehmen|entwicklung|anbieter|lösungen| company| development| provider)|entwickeln (?:wir )?(?:individuelle )?software"),
("Professional services",r"wirtschaftsprüfungs?gesellschaft|steuerberatungs?gesellschaft|rechtsanwaltsgesellschaft|unternehmensberatung|steuerberater|consulting firm"),
("Industrial equipment and service",r"partner für bau- und landmaschinen|baumaschinenhändler|fachhandel für den bau|industrieservice|baustoffhandel"),
("Logistics",r"internationaler autotransport|logistikdienstleister|spedition|logistikunternehmen|freight forwarder|transport logistics|transportunternehmen"),
("Engineering",r"ingenieurbüro|ingenieurgesellschaft|ingenieurdienstleister|engineering service provider"),
("Manufacturing",r"hersteller (?:von|für)|maschinenbauunternehmen|fertigungsunternehmen|industrieunternehmen|manufacturing company|manufacturer of|produzent von|produzieren (?:wir |seit )?(?:in |am |unsere )"),
("Financial services",r"versicherungsgesellschaft|versicherungsunternehmen|finanzdienstleister|genossenschaftsbank|kreditinstitut|bankengruppe|sparkasse"),
("Healthcare and medical technology",r"medizintechnikunternehmen|medizintechnik gmbh|pharmaunternehmen|pharmahersteller|krankenhausverwaltung|klinikverbund|gesundheitsdienstleister"),
("Retail and distribution",r"einzelhandelsunternehmen|handelsunternehmen|großhandel für|versandhändler|fachhändler"),
("Media and communications",r"medienunternehmen|werbeagentur|zeitungsverlag|druckerei|kommunikationsagentur")]
NEG=r"\b(?:kunden?|unseren kunden|für (?:die )?kunden|für die branche|lieferant(?:en)?|branchenlösungen|zielgruppen|case stud(?:y|ies)|industriebranchen|customer|customers|kundenprojekte|für hersteller|clients?|industries|fallstudie|erfolgsgeschichte|referenz(?:en|projekt)?|wechselte von|früher|partnerunternehmen)\b"
ROLES=(r"(?:Niederlassungsleiter(?:in)?|Leiter(?:in)? (?:HR|Personal(?:wesen)?|People & Culture|Finanzen|Einkauf|Verwaltung|Facility Management)|"
       r"HR[- ](?:Business Partner|Director|Manager(?:in)?|Leiter(?:in)?)|Personalchef(?:in)?|Personaldirektor(?:in)?|"
       r"Geschäftsführende[r]? Gesellschafter(?:in)?|Geschäftsleitung|Geschäftsführer(?:in)?|Head of People & Culture|"
       r"(?:Chief People Officer|Leitung HR|Betriebsleiter(?:in)?|Director Human Resources|Head of Human Resources)|"+facts.TITLE+r")")
PRO=re.compile(r"(?<!\w)(?:(?P<role>"+ROLES+r")\s*[:•|,–-]+\s*(?:Dr\. )?(?P<name>"+FULL_NAME+r")\b|(?P<who>"+FULL_NAME+r")\s*[,|•–:-]+\s*(?P<title>"+ROLES+r")\b)")
FALSE_NAME=r"\b(?:Kontakt|Impressum|Office|Manager|Personal|Human|Ansprechpartner|Kontaktieren|Team|Adresse|Vorstand|Leitung|Karriere|Einkauf|Deutschland|Telefon|Mehr|Unser|Unsere|Werden|Jobs|Standort|Managing|Director|Hier|Jetzt|Zum|Wir|Geschäftsführung|Gesellschaft|Handelsregister|Legal|Informationen|Weitere|Email|Geschäftsführer|Datenschutz|Sie|Administration|Business|Das|Alle|GmbH|Portal|Presse|Bitte|Niederlassung|Alleiniger|Group|Springe|Für|Your|About|Online|People|Newsletter|Bereich|Zur|Herr|Frau|Termine|Fragen)\b"
MEAL=r"\b(?:[Bb]etriebs[- ]?kantine|kantine|betriebsrestaurant|mitarbeiterrestaurant|personalrestaurant|mitarbeiterkantine|essenszuschuss|verpflegungszuschuss|essensmarken|essensgutschein|mittagessen|mitarbeiterverpflegung|lunch(?: benefits?)?|staff restaurant|cafeteria|meal (?:allowance|voucher|subsidy)|canteen|catering|kantinenessen)\b"


def name_part(name):
    return re.sub(r"\s+"+LEGAL+r"$","",name,flags=re.I).strip()


def names(p,text):
    return bool(p.get("domain") and (p["name"].casefold() in text.casefold() or
        len(name_part(p["name"]))>=4 and re.search(r"(?<!\w)"+re.escape(name_part(p["name"]))+r"(?!\w)",text,re.I)))


@lru_cache(40)
def towns(vals):
    return re.compile(r"(?:"+"|".join(re.escape(v) for v in sorted(vals,key=len,reverse=True))+r")\b",re.I)


def local_address(page,p,cfg):
    body=re.sub(r"\b(KG|GmbH|AG)(?=[A-ZÄÖÜ][a-zäöü])",r"\1 • ",page["text"])
    path=urlsplit(page["url"]).path
    names_map=geo.places(cfg)
    if re.search(r"impressum|datenschutz|privacy|imprint|legal-notice|pressekontakt|/events?/|/messe/",path,re.I):
        return
    for m in STREET.finditer(body):
        t=towns(tuple(names_map)).match(body,m.end())
        if not t:continue
        town=next(v for k,v in names_map.items() if k.casefold()==t[0].casefold())
        if not geo.allowed(town,m["postal"],cfg):continue
        before=body[max(0,m.start()-135):m.start()]
        context=before+body[m.start():t.end()+48]
        header=page["title"]+" "+path
        if re.search(NOTSITE,context,re.I) or re.search(r"impressum|imprint|privacy|datenschutz|unser kunde",header,re.I):continue
        if not re.search(SITE,header+" "+context,re.I):continue
        if ENTITY.search(context) and not names(p,context):continue
        if not names(p,context) and any(not facts.related(host,p["domain"]) for host in
                re.findall(r"www\.([a-z0-9.-]+\.[a-z]{2,})",context,re.I)):continue
        if not names(p,context) and not (re.search(SITE,context,re.I) and names(p,header)):continue
        road=re.sub(r"^.*(?:\b"+LEGAL+r"\b|Anschrift|Anfahrt|Adresse|Büro|Standort|Kontaktdaten|Regionalzentrum|bei uns|Germany|Arbeitsort|in der|in)\s+","",m['road'],flags=re.I).strip()
        if not road or len(road)>62 or ENTITY.search(road) or len(road)<4:continue
        if re.search(r"(?i)\b(?:kontakt|telefon|finden|derzeit|postanschrift|anreise|ansprechpartner|mail|datum|öffnungszeiten|impressum|anschrift|germany|unternehmen)\b",road):continue
        yield f"{road} {m['number']}, {m['postal']} {town}",town,context


def activity(text,p):
    for line in re.split(r"[•|\n]|(?<=[.!?])\s+(?=[A-ZÄÖÜ])",text):
        if not 6<len(line)<570 or re.search(NEG,line,re.I):continue
        for label,pat in ACTIVITY:
            if re.search(pat,line,re.I) and (names(p,line) or re.search(
                    r"\b(?:unser|wir|your|als|we are|ihr|ihrer|führender|über uns|ist ein|sind ein|entwickeln|unabhängiger|unsere)\b",line,re.I)):
                yield label,line
                break


def staff_line(text,town,own):
    if re.search(r"weltweit|global|group.wide|konzern|insgesamt an|deutschlandweit|europaweit",text,re.I):
        return "Company or group"
    if re.search(r"in der Region|regional insgesamt|standorte[n]? (?:in|mit)|über .* standorte",text,re.I):
        return "Regional"
    if not town or re.search(r"pro jahr|zusätzlich|suchen|auszubildende|interviews|plätze|jobs|pro tag|bis zu|geplant|zukünftig|werden |an mehr|davon |besucher|projektteam",text,re.I):
        return "Unsupported"
    if re.search(r"einziger standort|einzigen standort|nur einen standort|sole site|only site",text,re.I) and own:
        return "Single-site estimate"
    if re.search(r"standort|niederlassung|arbeite[nst]+ (?:bei uns |hier |in |heute |derzeit |aktuell |rund )|in "+re.escape(town)+r" (?:beschäftigt|arbeiten|mit)|beschäftigt .{0,50} in "+re.escape(town)+r"|werk\b|büro|employs|based in|our site|location|local staff|regionalzentrum|team in",text,re.I):
        return "Workplace"
    return "Unsupported"


def contextual(q,pattern,radius):
    for m in re.finditer(pattern,q,re.I):
        yield q[max(0,m.start()-radius):m.end()+radius],m


def fresh(page,today):
    return all(0<=(today-v).days<=365 for v in (iso(page.get("retrieved")),iso(page.get("published"))) if v)


def quote_line(text,m,span=95):
    return text[max(0,m.start()-span):m.end()+span]


def past(text,day):
    return any(int(x)<day.year-1 for x in re.findall(r"\b(?:19|20)\d{2}\b",text)) or bool(
        re.search(r"\bdamals|waren|historisch|ehemals|früher|ehemalig|einst|previously|inzwischen geschlossen\b",text,re.I))


def opening(page,p,cfg,today,town):
    """Distinguish a dated completed opening from a separate earlier office closure."""
    body=page["text"]
    for clip,m in contextual(body,r"\b(?:eröffnet|bezogen|umgezogen|opened|relocated|expanded|erweitert)\b",155):
        # Keep the original dateline and event clause. A subsequent sentence can describe another place.
        end=re.search(r"[.!?](?:\s|$)|[•|]",body[m.end():m.end()+95])
        line=body[max(0,m.start()-190):m.end()+(end.start() if end else 94)]
        if not names(p,line) or not re.search(r"\b(?:büro|standort|niederlassung|werk|office|location|regionalzentrum)\b",line,re.I):continue
        if not town or geo.place(line,cfg)!=town or re.search(NEG+r"|geplant|wird |werden |schließ|geschlossen|ehemalig|soll |künftig|nicht |kein|proposed|will open|closed",line,re.I):continue
        stamp=None
        found=re.search(r"(\d{4}-\d\d-\d\d)|(\d{1,2})\.\s*(Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|\d{1,2})[ .]+(\d{4})",line,re.I)
        if found:
            month="januar februar märz april mai juni juli august september oktober november dezember".split()
            try:
                stamp=iso(found[1]) if found[1] else date(int(found[4]),int(found[3]) if found[3].isdigit() else month.index(found[3].lower())+1,int(found[2]))
            except ValueError:continue
        if not stamp:continue
        age=(today-stamp).days
        if 0<=age<=cfg.move_days and stamp<=iso(page["retrieved"]):
            yield fact("Office change","Current verified event",page,line,scope=town,method="Dated office announcement",
                confidence="High",employer=p["name"],period=str(stamp.year),event_date=str(stamp),age_days=age,window=cfg.move_days,
                reason="Completed local workplace change",interpretation="Check weekday attendance after the change.")


def analyze(p,cfg,today=None):
    today=today or date.today()
    domain=p.get("domain")
    # Identity is resolved upstream. Never run extractors on a directory as the employer.
    pages=[q for q in p["seeds"] if domain and facts.related(destination(q["url"]),domain)
           and iso(q.get("retrieved")) and iso(q["retrieved"])<=today and not HOSTILE.search(q["text"]+" "+q["title"])]
    direct=[q for q in pages if q["source"]=="extract" and names(p,q["title"]+" "+q["text"]) and
            not re.search(r"für unseren kunden|recruitment agency|customer story|case stud|unsere kunden|fallstudie|kundenreferenz",
                          q["title"]+" "+urlsplit(q["url"]).path+" "+q["text"][:150],re.I)]
    # Retain earlier, independently reviewed evidence separately and re-age it in the projection.
    doc=facts.analyze(dict(p,seeds=[],prior=p.get("prior",{})),cfg,today)
    fields=doc["fields"]
    for q in direct:
        if not re.search(SITE,q["title"],re.I):continue
        for match in STREET.finditer(q["text"]):
            line=q["text"][match.end():match.end()+60]
            for other,(town,pat,_) in geo.MARKETS.items():
                if other!=cfg.city and re.match(re.escape(town)+r"\b",line,re.I) and re.fullmatch(pat,match["postal"]):
                    doc["boundary"]="Outside"
    seen=doc["observations"]
    signals=[]
    staff=[]
    def add(k,value,page,excerpt,method,scope="Workplace",status="Verified",**more):
        if not fresh(page,today) and status in VALID:status="Historical"
        f=fact(value,status,page,excerpt,method=method,scope=scope,confidence=
               "High" if status=="Verified" else "Moderate" if status=="Supported estimate" else "Limited",**more)
        pool=seen.setdefault(k,[])
        if len(pool)<25 and not any(s["ref"]==f["ref"] for s in pool):pool.append(f)
        old=fields[k]
        if old["status"]=="Conflicting":return
        if status in VALID and old["status"] in VALID and k=="canteen" and old["value"]!=value:
            fields[k]=dict(old,status="Conflicting",confidence="Limited")
        elif status in VALID and (old["status"] not in VALID or
            (k=="buyer" and old.get("kind")=="Management referral" and more.get("kind")=="Relevant professional")):
            fields[k]=f
        elif status=="Historical" and old["status"]==UNKNOWN:fields[k]=f
    for q in direct:
        text=q["title"]+" • "+q["text"]
        add("website","https://"+domain+"/",q,q["title"],"Matched corporate identity","Employer")
        for addr,town,context in local_address(q,p,cfg):
            add("address",addr,q,context,"Operating workplace and postal geography",city=town)
        if fields["industry"]["status"] not in VALID:
            for label,line in activity(text,p):
                add("industry",label,q,line,"First-party business description","Employer")
                break
    a=fields["address"]
    town=(a.get("city") or geo.place(a["value"],cfg)) if a["status"] in VALID else ""
    if town in facts.cities(cfg.city):town=geo.core(cfg.city)
    for q in direct:
        text=q["text"]
        title=q["title"]
        local_page=bool(town and geo.place(title,cfg)==town and re.search(SITE,title,re.I))
        # Do not let a remote job or a national benefits menu set local provision.
        for clip,m in contextual(text,MEAL,100):
            site=geo.place(clip,cfg)
            if not town or (site and site!=town) or (not site and not local_page):continue
            if re.search(NEG+r"|öffentlich|nebenan|in der nähe|nachbar|umgebung|geplant|möchten|[?]|verpflegung unserer gäste|küchenpersonal|küchenhilfe|kantinenmitarbeiter|restaurantleiter",clip,re.I):continue
            aged="Historical" if past(clip,today) else "Verified"
            if re.search(r"onboarding|event|veranstaltung|sommerfest|einarbeitung|willkommenstag|welcome lunch|ersten arbeitstag|einmalig|weihnacht",clip,re.I):
                seen.setdefault("occasional",[]).append(fact("Occasional meal","Needs review",q,clip,method="Nonrecurring context"))
                continue
            if not re.search(r"unser|unsere|eigen|wir bieten|mitarbeit|vergünstig|zuschuss|subsid|benefit|employee|für dich|am standort|ihre vorteile|no canteen|keine? .*kantine|keine kantine|we offer|staff restaurant|für sie|betriebskantine|betriebsrestaurant",clip,re.I):continue
            if re.search(r"kantine|restaurant|canteen|cafeteria",m[0],re.I):
                absent=re.search(r"(?:keine|ohne|no|does not have (?:a )?)(?:\s+(?:eigene|betriebliche|on.site))?\s+(?:betriebskantine|kantine|betriebsrestaurant|canteen|cafeteria)",clip,re.I)
                if not absent and re.search(r"nicht|keine|ohne |no |closed|geschloss",clip,re.I):continue
                add("canteen","Confirmed absence" if absent else "Confirmed canteen",q,clip,"Explicit site provision",status=aged,city=town)
            elif not re.search(r"kein|ohne |no |not |nicht ",clip,re.I):
                value=("Meal subsidy" if re.search("zuschuss|marken|gutschein|allowance|voucher|subsid",m[0],re.I) else
                   "External lunch provision" if re.search("liefer|cater|anbieter|external",clip,re.I) and re.search("täglich|regelmäßig|daily|werktags|anbieter",clip,re.I) else
                   "Recurring lunch" if re.search("täglich|regelmäßig|daily|werktags|jeden|wöchentlich",clip,re.I) else "")
                if value:add("meals",value,q,clip,"Workplace meal evidence",status=aged,city=town)
        if town:
            for m in PRO.finditer(text):
                name=m["name"] or m["who"]
                role=m["role"] or m["title"]
                context=quote_line(text,m,56)
                if re.search(FALSE_NAME,name) or geo.place(name,cfg) or re.search(NEG+r"|ehemalig|former|vacancy|wir suchen|bewerb|recruit|sucht|m/w|global|als gast|wechselte|gesucht|stellenausschreibung",context,re.I):continue
                if ENTITY.search(context) and not names(p,context):continue
                if geo.place(context,cfg) not in ("",town):continue
                if re.search("Standort|Niederlassung|Betriebsleiter",role) and geo.place(context,cfg)!=town:continue
                if re.search(r"(?i)bewerbung|zeugnis|kununu|testimonial|interview mit|zitat|sagen.unsere.mitarbeiter",q["url"]):continue
                kind="Management referral" if re.search(r"Geschäfts|Director$|CEO|CFO|Niederlassung",role) else "Relevant professional"
                if re.search(r"stellenangebot|stellenanzeige|/jobs/|/stellen/|/vacancies/|/job/",q["url"],re.I):
                    seen.setdefault("referrals",[]).append(fact(name+" · "+role,"Needs review",q,context,method="Recruitment contact"))
                    continue
                add("buyer",name+" · "+role,q,context,kind,"Employer",
                    "Historical" if past(context,today) else "Verified",person=name,role=role,employer=p["name"],authority=False,kind=kind)
            for match in re.finditer(r"regelmäßig vor ort|regularly on site|arbeiten täglich vor ort|on site every weekday",text,re.I):
                line=quote_line(text,match,80)
                if geo.place(line,cfg)==town and not re.search(NEG,line,re.I):
                    add("attendance","Regular attendance",q,line,"Explicit attendance statement",city=town)
            for event in facts.events_for(q,p,cfg,today,True):
                if event["status"]=="Current verified event" and (
                        geo.place(event["scope"],cfg)!=town or not fresh(q,today) or re.search(NEG,event["excerpt"],re.I)):
                    event.update(status="Attributed event",reason="Recheck site, date or subject",confidence="Limited")
                signals.append(event)
            if fresh(q,today):
                signals.extend(opening(q,p,cfg,today,town))
        if not STAFF.search(text) and not re.search(r"mitarbeit|beschäftigte|employees",text,re.I):continue
        for match in STAFF.finditer(text):
            sample=quote_line(text,match,110)
            context=re.split(r"•|\.\s+(?=[A-Z])",text[max(0,match.start()-120):match.start()])[-1]+match[0]+re.split(r"•|\.\s+(?=[A-Z])",text[match.end():match.end()+100])[0]
            site=geo.place(context,cfg)
            basis=staff_line(context,site,True)
            lo=amount(match["lo"])
            hi=amount(match["hi"] or match["lo"])
            match_in_context=STAFF.search(context)
            usable=bool(match_in_context and town and site==town and basis in ("Workplace","Single-site estimate") and
                0<lo<=hi<=200000 and not re.search(NEG+r"|mehr als|über \d|<|>|mindestens|over \d|more than|höchstens|weltweit|in ganz|standorten|prozent",context,re.I)
                and (not ENTITY.search(context) or names(p,context)) and facts.reading.count_allowed(context,match_in_context))
            historical=past(context,today) or not fresh(q,today)
            if len(staff)<24:
                staff.append(dict(count=lo,upper=hi,entity=p["name"],site=site,period=q.get("published") or "",url=q["url"],
                    support=usable and not historical,entity_match=bool(site==town and town),reason=basis,excerpt=sample))
            if usable:
                approx=hi!=lo or basis.startswith("Single") or re.search(r"\brund|etwa|circa|around|about|nearly|fast |knapp|ca\.",context,re.I)
                add("workforce",str(lo)+"–"+str(hi) if lo!=hi else ("≈" if approx else "")+str(lo),q,context,
                    basis+" · on-site count",status="Historical" if historical else "Supported estimate" if approx else "Verified",
                    lower=lo,upper=hi,city=site,basis=basis+" statement, no attendance inference")
        for row in facts.reading.table_rows(q,p,cfg,True,today):
            if row["support"] and town and geo.place(row["site"],cfg)==town:
                add("workforce",str(row["count"]),q,row["excerpt"],"Dated entity table",city=town,
                    lower=row["count"],upper=row["count"],basis=row["period"])
    # A regional employer profile may support a bounded site estimate, never a global total.
    for q in p.get("secondary",[]):
        if not town or not fresh(q,today) or not iso(q.get("published")) or q["source"]!="extract":continue
        if HOSTILE.search(q["text"]) or not destination(q["url"]):continue
        for match in STAFF.finditer(q["text"]):
            line=quote_line(q["text"],match,112)
            if (not names(p,line) or geo.place(line,cfg)!=town or staff_line(line,town,False)!="Workplace"
                or re.search(NEG+r"|rund um|mehr als|über \d|<|>|mindestens|working at|weltweit|standorten",line,re.I)
                or past(line,today) or len(ENTITY.findall(line))!=1 or not facts.reading.count_allowed(q["text"],match)):
                continue
            lo,hi=amount(match["lo"]),amount(match["hi"] or match["lo"])
            if 0<lo<=hi<=200000:
                add("workforce","≈"+str(lo) if lo==hi else f"{lo}–{hi}",q,line,"Dated regional site profile",
                    status="Supported estimate",lower=lo,upper=hi,city=town,basis="External employer and site match")
    # Keep contradictory workforce scopes for review instead of choosing the larger total.
    valid=[v for v in seen.get("workforce",[]) if v["status"] in VALID and v.get("lower")]
    if valid and max(v["lower"] for v in valid)>min(v["upper"] for v in valid)*1.25:
        fields["workforce"]=dict(fields["workforce"],status="Conflicting",confidence="Limited")
    unique={}
    order=["Current verified event","Historical event","Attributed event","Detected clue","Rejected event"]
    for s in sorted(signals,key=lambda e:order.index(e["status"])):
        unique.setdefault((s["value"],s["event_date"],s["status"],s["scope"]),s)
    doc.update(staff_rows=staff,observations={k:v[:12] for k,v in seen.items() if v},
               signals=list(unique.values())[:25],captures=len(pages))
    return doc
