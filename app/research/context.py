"""Scoped reading of one first-party passage at a time."""
import re
from ..campaign import CITIES, ALIASES
from .discovery import SUFFIX, brand, cities, geography, norm

ROLE=(r"Gruppenleiter(?:in)? (?:Verwaltung\s*/\s*)?Personal|Personalmanagement|Leitung Verwaltung|"
      r"Leitung People (?:and|&) Culture|HRBP|Employee Experience Manager|Head of Employee Experience|People and Culture Manager|People & Culture Manager|"
      r"Personalabteilung|Leitung Facility Management|Head of Workplace Experience|Workplace Experience Manager|People Operations Manager|"
      r"HR Business Partner|Personalreferent(?:in)?|Head of People Operations|People Operations|Human Resources Manager|"
      r"HR Manager|Office Management|Head of Facilities|Procurement Manager|Leiter(?:in)? Einkauf|Facility Management|"
      r"Finance Director|Leitung Finanzen|Leiter(?:in)? Finanzen|Head of Finance|Talent Acquisition Specialist|"
      r"Head of People(?: (?:&|and) Culture)?|Head of HR|Head of Procurement|Leitung Personal|"
      r"Geschäftsführ(?:er(?:in)?|ung)|Managing Director|Office Manager(?:in)?|"
      r"Personalleiter(?:in)?|Personalleitung|Leiter(?:in)? Personal|HR Director|CEO|CFO|"
      r"Workplace Manager|Facility Manager|Büroleitung|Standortleitung|Einkaufsleitung|"
      r"Head of Workplace|Head of Office Management|Director of Human Resources")
PERSON=r"(?:Dr\. )?[A-ZÄÖÜ][a-zäöüßéè-]{1,24}(?: (?:von |van |de )?[A-ZÄÖÜ][a-zäöüßéè-]{1,30}){1,2}"
BUYER=re.compile(r"\b("+ROLE+r")\s*[:|–-]?\s*("+PERSON+r")\b|\b("+PERSON+r")\s*(?:[,|–-]|\sist\s|\sis\s)\s*("+ROLE+r")\b")
FORMER=r"former|ehemalig|bis 20|verließ|ausgeschieden|previous|retired|frühere|war (?:bis|seit)|zuletzt|a\.D\.|left the|nicht mehr"
JOB=r"gesucht|bewerb|stellenangebot|stellenanzeige|hiring|vacancy|apply|wir suchen|w/m/d|m/w/d|vacancies|stellenbeschreibung"
CLOSED=r"nicht mehr|abgelaufen|besetzt|expired|closed|no longer|vergeben|not hiring|Stelle ist geschlossen"


def other_employer(line,profile):
    # A domain alone is not proof of employment on subsidiary or customer pages.
    expected={norm(n) for n in [profile.get("legal"),*profile.get("aliases",[])] if n}
    for m in re.finditer(r"\b([\wäöüÄÖÜ&-]+)\s+("+SUFFIX+r")\b",line):
        prefix=norm(line[max(0,m.start()-80):m.end()])
        if any(prefix.endswith(name) for name in expected):
            continue
        if not expected and brand(m[0]) in norm(profile["id"].split(".")[0]):
            continue
        return True
    return False


def passages(text,profile,cfg,city):
    pieces=[m for m in re.finditer(r"[^•]+",text)]
    places=cities(cfg.city)
    demonym=r"\b(?:"+"|".join(re.escape(p) for p in places)+r")er (?:Innenstadt|Büro|Standort|Niederlassung|Team|Werk)\b"
    for idx,part in enumerate(pieces):
        s=part[0]
        offset=part.start()
        if len(s.strip())<3:
            continue
        # A heading may lend its scope to the first factual sentence, never across a second section.
        prev=pieces[idx-1][0].strip() if idx else ""
        inherit=bool(prev and len(prev)<=95 and (re.search(city,prev,re.I) or re.search(demonym,prev,re.I))
                     and not re.search(r"\d|[?!]|benefits|stellenanzeigen|kunden",prev,re.I))
        if inherit:
            s=text[pieces[idx-1].start():part.end()]
            offset=pieces[idx-1].start()
        for match in re.finditer(r".+?(?:(?<=[a-zäöüß])[.!?](?=\s+[A-ZÄÖÜ])|$)",s):
            line=match[0].strip()
            if not 3<len(line)<=680:
                continue
            start=offset+match.start()
            lead=s[:match.start()].strip()
            if (lead and len(lead)<=110 and re.search(city,lead,re.I)
                and re.match(r"(?:Dort|Hier|Wir |An diesem Standort|There |We |It |The (?:office|site|team))",line)):
                line=text[offset:offset+match.end()].strip()
            tail=text[offset+match.end():offset+match.end()+100]
            if re.search(JOB+"|"+ROLE,line,re.I) and re.match(r"[\s•.]*("+CLOSED+"|"+FORMER+r")",tail,re.I):
                continue
            if re.search(ROLE,line,re.I) and re.search(FORMER,prev,re.I):
                continue
            if other_employer(line,profile) or (prev and len(prev)<100 and other_employer(prev,profile)):
                continue
            elsewhere=any(not re.match(city,loc,re.I) for loc in
                re.findall(r"(?:Standort|Niederlassung|office in|[Ii]n|at our) ([A-ZÄÖÜ][a-zäöüß-]{2,})",line)
                if loc.casefold() not in ("der","the","unserer","unserem","diesem","dieser","ganz"))
            elsewhere=elsewhere or any(re.search(r"\b"+re.escape(place)+r"\b",line,re.I)
                for key in set(CITIES)|set(ALIASES) if key!=cfg.city for place in cities(key))
            local=bool((geography(line,cfg)=="city" or re.search(demonym,line,re.I)) and not elsewhere)
            yield line,local


def professional(line,local,row,profile,cfg,put):
    if re.search(JOB+"|"+FORMER,line,re.I):
        return
    named=profile.get("legal")
    explicit=None
    if named:
        explicit=re.search(r"\b((?i:"+ROLE+r")) (?:of|der|bei) "+re.escape(named)+
                           r" (?:ist|is) ("+PERSON+r")\b",line)
    responsibility=re.search(r"\b("+PERSON+r") (?:leitet|verantwortet|heads|oversees) (?:das |die |den |the )?("+ROLE+r")\b",line)
    inverted=re.search(r"\b(?:leitet|verantwortet) ("+PERSON+r") (?:das |die |den )?("+ROLE+r")\b",line)
    if named and named in line:
        responsibility=responsibility or inverted
    matches=[explicit] if explicit else [responsibility] if responsibility else list(BUYER.finditer(line))
    for m in matches:
        role,name=(m[2],m[1]) if m is responsibility else (m[1] or m[4],m[2] or m[3])
        if cfg.commercial and re.match(r"\s+(?:der|des|of|bei)\s+[A-ZÄÖÜ]",line[m.end():]):
            from .subjects import key
            expected=key(profile.get("legal") or profile["name"])
            if expected not in norm(line[m.end():m.end()+85].split(",")[0]):
                continue
        if re.search(r"(?i)kontakt|stellen|team|werden|office manager|personalabteilung|impressum|register|manager|unternehmen|gmbh|\b(?:office|group|gruppe|standort|branch)\b",name):
            continue
        roster=bool(re.search(r"/(team|people|management|about|ueber-uns|impressum|imprint|legal-notice|leadership)(/|$)",row["url"],re.I))
        office=bool(re.search(r"/(?:standorte|locations|offices)/",row["url"]) and local)
        declared=bool(re.search(r"\b(?:ist|is|als|our|unser\w*)\b",line,re.I))
        strong=(roster or office or (declared and local) or bool(explicit) or bool(responsibility and named and named in line)) and len(matches)==1
        if re.search(r"[,:]\s*"+PERSON+r"\b",line[m.end():]) or re.search(r"\b20\d\d\b",line):
            strong=False
        recruiter=bool(re.search("Talent Acquisition",role,re.I))
        direct=bool(re.search(r"office|workplace|people|employee experience|HR\b|personal|facility|büroleitung|beschaffung|einkauf|procurement|human resources",role,re.I))
        direct=direct or bool(re.search("Einkauf|Facilities|Büroleitung|Verwaltung|HRBP",role,re.I))
        site_lead=office and role.startswith(("Geschäfts","Managing","Standort"))
        match=direct or site_lead or (local and "standort" in role.lower()) or (
               cfg.persona=="Managing Director" and role.startswith(("Geschäfts","Managing","CEO"))) or (
               cfg.persona=="Finance / CFO" and re.search(r"CFO|finanz|finance",role,re.I) is not None)
        authority=bool(re.search(r"(?:responsible for|manages|verantwortlich für|entscheidet über) (?:die )?(?:lunch procurement|meal procurement|Kantinenvergabe|Mittagsverpflegung)",line,re.I)
                       and not re.search(r"nicht|not |kein",line,re.I))
        put("buyer",name+" · "+role,m[0],"Check current role and employer",True,
            role=role,person=name,scope="local" if local else "company",employer=profile.get("legal") or profile["id"],
            direct=direct,strong=strong,authority="Documented" if authority else "Unconfirmed",
            relevance="Workplace or people function" if direct else "Named local site leader" if site_lead else "Executive role, check persona",
            relevant=bool((match and not recruiter) or authority),identity_supported=True,relationship=strong,
            current_role=strong,site_relevance=local,role_family="Recruitment" if recruiter else role)


def resolve_people(items,domain):
    people=[c for c in items if c["field"]=="buyer" and c["source"]=="extract"]
    def imprint(c):
        return bool(re.search(r"/(impressum|imprint|legal-notice)/?$",c["url"]))
    listed={c["person"] for c in people if imprint(c)}
    for c in people:
        if not c["strong"] or not (c["url"].split("/")[2]==domain or c["url"].split("/")[2].endswith("."+domain)):
            continue
        if imprint(c) and len(listed)>1:
            c["reason"]="Shared imprint or several role holders. Confirm the legal employer."
            continue
        if c["scope"]!="local" and len(listed)>1 and not c["direct"]:
            continue
        c.update(status="supported",independent=True,
                 reason="Named role on first-party page. "+("Relevant candidate." if c["relevant"] else "Role only.")+
                         (" Lunch authority unconfirmed." if c["authority"]=="Unconfirmed" else " Direct responsibility stated."))


def role_hints(rows,profile,cfg):
    """Professionals in recruiting boilerplate remain outside the facts/review API."""
    from .evidence import HOSTILE
    from .sources import root
    pattern=re.compile(r"(?:## |Kontakt: |Contact: |Ansprechperson: )("+PERSON+r"?)\s*[,|–-]?\s*"
                       r"((?:Junior |Senior )?(?:Talent Acquisition Specialist|Recruiter|HR Business Partner|Personalreferent(?:in)?))\b")
    found={}
    for row in rows:
        if root(row["url"])!=profile["id"] or HOSTILE.search(row["title"]+" • "+row["text"]):
            continue
        if row["source"]=="extract" and not other_employer(row["text"],profile):
            named=re.search(r"\b("+PERSON+r") wird die (?:neue )?(Niederlassung|Geschäftsstelle) leiten",row["text"])
            if named and geography(row["text"],cfg)=="city":
                found[named.groups()]=dict(person=named[1],role="Announced branch lead",current_role=False,
                    source=row["source"],url=row["url"],excerpt=named[0],retrieved=row["retrieved"],
                    classification="Local leadership",relevant=True,authority="Unconfirmed",
                    reason="Named in an announcement. Confirm current role and purchasing remit.")
        for match in pattern.finditer(row["text"]):
            sample=row["text"][max(0,match.start()-35):match.end()+60]
            if re.search(FORMER+"|our client|unseren Kunden",sample,re.I):
                continue
            found.setdefault(match.groups(),dict(person=match[1],role=match[2],excerpt=match[0],
                url=row["url"],source=row["source"],retrieved=row["retrieved"],
                reason="Recruiting contact. Verify current employer, function and location."))
    return list(found.values())[:10]


def imprint_role(text,row,profile,cfg,emit):
    """Keep the evidenced chair of management separate from local buying authority."""
    legal=profile.get("legal")
    if not legal or not re.search(r"/(?:impressum|imprint)(?:\.html)?/?$",row["url"]):
        return
    if norm(legal) not in norm(text) or other_employer(text,profile):
        return
    m=re.search(r"(?i:Geschäftsführer|Managing Directors?)\s*•\s*("+PERSON+r")\s*\((?:Vors\.|Chair)\)",text)
    if not m or re.search(FORMER,text,re.I):
        return
    emit("buyer",m[1]+" · Managing director (chair)",m[0],m[0],"Registry management role",True,
         role="Managing director (chair)",person=m[1],scope="company",employer=legal,direct=False,
         strong=True,authority="Unconfirmed",relevance="Executive role only",
         relevant=cfg.persona=="Managing Director",identity_supported=True,relationship=True,
         current_role=True,site_relevance=False,role_family="Management")
