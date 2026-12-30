"""Observation-level interpretation. A snippet can explain a decision without verifying it."""
import re

from .provider import clean

NUMBER=r"\d{1,3}(?:[.,]\d{3})+|\d{1,6}"
PERSONNEL=r"mitarbeit(?:ende[nr]?|er(?:innen)?)|beschäftigte[nr]?|angestellte[nr]?|employees|staff(?: members)?|people|workers"
STAFF=re.compile(rf"(?i)(?<![\d.,])(?P<lo>{NUMBER})(?:\s*(?:–|-|bis|to)\s*(?P<hi>{NUMBER}))?\s+(?:{PERSONNEL})\b")
SPLIT=re.compile(rf"(?<![\d.,])({NUMBER})\s*\(([^()|]{{3,120}})\)")
PERIOD=re.compile(r"(?i)\b(?:stichtag|berichtsjahr|berichtszeitraum|stand\s*:|as of|reporting (?:period|year)|year ended)"
                  r"\s*[: .]*(?:\d{1,2}[./-]\d{1,2}[./-])?((?:19|20)\d{2})\b")
MOVE_CONTEXT=re.compile(r"(?i)\b(?:umzug|büro|büros|office|standort|niederlassung|firmensitz|arbeitsstätte|"
                        r"hauptsitz|hauptverwaltung|werk|factory|headquarters|facility|campus|relocation|plant)\b")
NO_EVENT=re.compile(r"(?i)datenschutz|personenbezogen|daten.{0,60}bezogen|aus anderen quellen|privacy policy|"
                    r"gründete|gegründet|founded|gründungsjahr|erst[eé][nsr]? (?:druckerei|firma)|company history")
MEAL_TYPES=[
    ("Onboarding lunch",r"onboarding|erste[nrm]? arbeitstag|first (?:working )?day|welcome lunch|einarbeitung"),
    ("Event catering",r"veranstaltung|event catering|barcamp|workshop|betriebsausflug|sommerfest|weihnachtsfeier"),
    ("Employee-funded meal",r"selbstzahler|selbst bezahl|auf eigene kosten|eigenanteil|employee[- ]paid|at (?:their|your) own expense"),
    ("Meal subsidy",r"essenszuschuss|verpflegungszuschuss|meal subsidy|lunch subsidy|lunch voucher|essensgutschein"),
    ("External lunch provision",r"cateringanbieter|external (?:catering|lunch provider)|externen? (?:caterer|anbieter)"),
    ("Recurring lunch",r"jeden (?:tag|montag|dienstag|mittwoch|donnerstag|freitag)|täglich|wöchentlich|weekly|every (?:weekday|day)|daily|regelmäß"),
    ("Occasional team meal",r"gemeinsam\w* mittagessen|team lunch|gelegentlich|occasionally|sporadisch"),
]
FOOD=re.compile(r"(?i)mittagessen|lunch\b|essens(?:zuschuss|gutschein)|verpflegung|meal (?:benefit|voucher|subsidy)|catering")
FACILITIES=[("Kitchen facilities",r"teeküche|mitarbeiterküche|kitchenette|office kitchen|gemeinschaftsküche"),
            ("Leisure facilities",r"\bgrill\b|barbecue|dachterrasse|liegestühl|table football")]
NEGATIVE=re.compile(r"(?i)\b(?:keine?[nmsr]?|ohne|no|not|neither|cancelled|abgeschafft|geplant|planned)\b|"
                    r"mehraufwendungen|reisekosten|verpflegungskosten|\?")


def aux_meals(text):
    history=""
    for piece in re.split(r"[•;\n]|(?<=[.!?])\s+(?=[A-ZÄÖÜ])",text):
        line=piece.strip()
        if not line:
            continue
        if not NEGATIVE.search(line):
            if FOOD.search(line):
                for label,pattern in MEAL_TYPES:
                    context=history[-400:]+" "+line if label in ("Onboarding lunch","Event catering") else line
                    if re.search(pattern,context,re.I):
                        yield label,context[-310:]
                        break
            for label,pattern in FACILITIES:
                if re.search(pattern,line,re.I):
                    yield label,line
        history=(history+" "+line)[-480:]


def normalize(s):
    return re.sub(r"[\W_]+","",s.casefold())


def table_rows(page,profile,cfg,direct,today):
    """Keep the other occupants. Only explicitly named, dated entity rows are promotable."""
    from .lead_facts import location,amount,at_site
    text=page["text"]
    seen=set()
    for part in re.finditer(r"[^•\n]{1,950}",text):
        line=part[0]
        area=text[max(0,part.start()-240):part.end()]
        if not re.search(PERSONNEL,area,re.I):
            continue
        rows=[(m[2],m[1]) for m in SPLIT.finditer(line)]
        cells=[c.strip() for c in line.split("|") if c.strip()]
        if len(cells)>=3 and not rows and re.search(PERSONNEL,line,re.I):
            for i,c in enumerate(cells[:-1]):
                if re.search(r"(?i)\b(gmbh|ag|kg|se|ltd|inc)\b",c) and re.fullmatch(NUMBER,cells[i+1]):
                    rows.append((c,cells[i+1]))
            # A count in a column only inherits its entity from a unique header at the same index.
            headers=[v.strip() for v in re.split(r"[•\n]",text[:part.start()])[-3:] if "|" in v and not re.fullmatch(r"[ |:-]+",v)]
            if headers and not rows:
                columns=[c.strip() for c in headers[-1].split("|") if c.strip()]
                if len(columns)==len(cells):
                    rows.extend((h,n) for h,n in zip(columns,cells) if re.fullmatch(NUMBER,n)
                                and re.search(r"(?i)\b(gmbh|ag|kg|se|ltd|inc)\b",h))
        years=set(PERIOD.findall(area))
        period=next(iter(years)) if len(years)==1 else ""
        site=location(area,cfg) if at_site(area,cfg) else None
        for name,value in rows:
            number=amount(value)
            if not 0<number<=200000 or (name,number,period,site) in seen:
                continue
            seen.add((name,number,period,site))
            hit=normalize(name)==normalize(profile["name"])
            current=bool(period and int(period)==today.year and int(period)<=int(page["retrieved"][:4]))
            ok=bool(hit and site and current and direct and not re.search(
                r"(?i)fte|weltweit|global|regional|capacity|kapazität|geplant|planned|arbeitsplätze|vorjahr",area))
            yield dict(count=number,entity=clean(name,120),entity_match=hit,site=site,period=period,
                       support=ok,excerpt=clean(area[-316:],320),url=page["url"],
                       reason=("Other entity" if not hit else "Missing site attribution" if not site else
                               "No explicit reporting period" if not period else "Historical or future period" if not current
                               else "Dated workplace row" if ok else "Insufficient primary evidence"))
    for m in STAFF.finditer(text):
        nearby=text[max(0,m.start()-145):m.end()+100]
        if not re.search(r"(?i)am standort|at the site|shared site|gesamtstandort",nearby):
            continue
        if not location(text[max(0,m.start()-220):m.end()+120],cfg):
            continue
        if (len(list(STAFF.finditer(text)))<2 and not re.search(r"(?i)gemeinsam|shared site|gesamtstandort",nearby)
                and not re.search(r"(?i)\d+\s+(?:fest |permanently )?(?:angestellten|employed)\s+(?:mitarbeit|staff)",text)):
            continue
        yield dict(count=amount(m["lo"]),entity="",entity_match=False,site=location(text,cfg),
                   period="",support=False,excerpt=clean(nearby,310),url=page["url"],reason="Site total or occupational subset. Check entity.")


def count_allowed(line,m):
    prefix=line[:m.start()]
    return not (re.search(r"(?i)\b(?:seit|until|year|in|im jahr|gegründet|founded|as of|by|bis|ab)\s+$",prefix)
        or re.search(r"(?i)vollzeitstellen|fte\b|ftes\b|regional|europe-wide|bundesweit|all locations|international|"
                     r"geplant|künftig|zukünft|eröffnet|standortübergreifend|capacity|personalbedarf|other employers",line)
        or not m["hi"] and 1900<=int(m["lo"].replace(".","").replace(",",""))<=2099 and
           not re.search(r"(?i)(?:arbeiten|employs?|beschäftig\w*|around|rund|etwa|about)\s+$",prefix))


def event_period(line,stamp,today,limit):
    years=set(re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)",line))
    year=next(iter(years)) if len(years)==1 else ""
    if stamp or not year:
        return year,False
    from datetime import date
    return year,(today-date(int(year),12,31)).days>limit


def corroborated_address(profile,cfg,today):
    """Two independent first-party paths, same named employer and address, one workplace context."""
    from . import lead_facts as facts
    from urllib.parse import urlsplit
    if profile.get("ambiguous") or not profile.get("domain"):
        return
    towns="|".join(re.escape(c) for c in facts.aliases(cfg))
    address=re.compile(r"(?i)\b((?:[a-zäöüß.-]{2,30}[- ]){0,2}[\wäöüß.-]+(?:straße|strasse|str\.?|weg|platz|ring|allee|park|gasse|damm|markt|ufer)"
                       r"\s+\d{1,4}[a-z]?)\s*[,|• ]*\s*(?:D-)?(\d{5})\s+("+towns+r")\b")
    work_context=re.compile(r"(?i)karriere|careers?|standort|location|anfahrt|wegbeschreibung|office|hauptsitz|niederlassung|zentrale|branch|\bwerk\b|büro|workplace")
    excluded=re.compile(r"(?i)rechnung|lieferadresse|briefkasten|postfach|registersitz|verantwortlich für|ehemalig|logistikpartner|"
                        r"lieferant|geschäftspartner|billing|shipping|previous address|registered office|vormals|umzug|kunden|veranstaltungsort")
    docs={}
    for p in profile["seeds"]:
        if p["source"]!="extract" or not facts.related(facts.destination(p["url"]),profile["domain"]):
            continue
        if facts.HOSTILE.search(p["text"]) or not facts.iso(p["retrieved"]):
            continue
        if any(not 0<=(today-v).days<=365 for v in (facts.iso(p["retrieved"]),facts.iso(p.get("published"))) if v):
            continue
        path=urlsplit(p["url"]).path.lower().rstrip("/")
        if re.search("datenschutz|privacy|agb|terms|cookie|supplier",path):
            continue
        for match in address.finditer(p["text"]):
            line=p["text"][max(0,match.start()-120):match.end()+42]
            if excluded.search(line) or not facts.same_subject(line,profile):
                continue
            if normalize(profile["name"]) not in normalize(line):
                continue
            road=match[1]
            if facts.OTHER.search(road) or len(road)>65:
                continue
            value=f"{road}, {match[2]} {match[3]}"
            workplace=bool(work_context.search((path+" "+p["title"]+" "+line).replace(profile["name"],"")))
            docs.setdefault(normalize(value),{})[path]=(p,workplace,line,value,match[3])
    for group in docs.values():
        workplace=next((x for x in group.values() if x[1]),None)
        if len(group)<2 or not workplace:
            continue
        other=next(x for x in group.values() if x is not workplace)
        yield facts.fact(other[3],"Verified",other[0],other[2],scope="Workplace",
                         method="Two named site sources",city=other[4],confidence="High",
                         second_source=workplace[0]["url"],second_excerpt=clean(workplace[2],240))


def office_address(page,profile,cfg):
    """Explicit employer directions or place of work. Reject registered seats and third parties."""
    from . import lead_facts as facts
    from urllib.parse import urlsplit
    path=urlsplit(page["url"]).path.casefold()
    header=page["title"]+" "+path
    if re.search(r"(?i)impressum|imprint|datenschutz|privacy|legal.notice|pressekontakt|registersitz|veranstaltung",header):
        return
    towns="|".join(re.escape(c) for c in facts.aliases(cfg))
    address=re.compile(r"(?<![\w-])((?:[A-ZÄÖÜ][\wäöüß.-]{1,28}[- ]){0,2}[\wäöüß.-]+(?:straße|strasse|str\.?|weg|platz|ring|allee|park|gasse|damm|markt|ufer)"
                       r"\s+\d{1,4}[a-z]?)\s*[,|• ]*\s*(?:D-)?(\d{5})\s+("+towns+r")\b",re.I)
    body=page["text"]
    if re.search(r"(?i)für unseren kunden|personalvermittlung|für unseren auftraggeber|our client",body[:1200]):
        return
    for m in address.finditer(body):
        context=body[max(0,m.start()-155):m.end()+45]
        if (not facts.same_subject(context,profile) or re.search(
            r"(?i)pressekontakt|kund[e]|lieferadresse|rechnungsadresse|postfach|ehemalig|ehemals|registersitz|"
            r"vormals|veranstaltungsort|seminar|anmeldung|hotel|vorher|ursprünglich|registered office|bis zum",context)):
            continue
        operating=r"(?i)anfahrt|wegbeschreibung|räumlichkeiten|arbeitsort|arbeitsplatz|arbeitsstätte|unser werk|jobs bei|arbeiten bei|niederlassung|directions to|place of work"
        if not re.search(operating,header+" "+context):
            continue
        if not re.search(re.escape(profile["name"]),context,re.I) and not re.search(operating,context):
            continue
        road=re.sub(r"(?i)^.*(?:\bGmbH|\bAG|\bKG|\bSE|\bUG|Anfahrt|Adresse|Germany|Arbeitsort|am|der|in)\s+","",m[1]).strip()
        if not road or facts.OTHER.search(road) or len(road)>62:
            continue
        yield f"{road}, {m[2]} {m[3]}",m[3],header[:65]+" • "+context
