"""Lossless workforce semantics, independent of the model's paraphrase."""
import re

NUM=r"(?:\d{1,3}(?:[., \u00a0\u202f]\d{3})+|\d{1,6})"
UNIT=(r"(?:Mitarbeiterinnen und Mitarbeiter|Kolleginnen und Kollegen|Mitarbeit\w*(?:[:/\\*]innen)?|"
      r"Beschäftigte\w*|employees|people|workers|staff(?: members)?|Menschen|Personen|Kolleg\w*)")
MOD=(r"mehr als|über|mindestens|rund|etwa|ca\.?|circa|knapp|fast|weniger als|höchstens|bis zu|"
     r"over|more than|at least|around|about|up to|less than|fewer than|nearly|approximately|almost")
STAFF=re.compile(r"(?<![\d.,])\b(?:(?P<mod>"+MOD+r")\s+)?(?P<n>"+NUM+
    r")(?:\s*(?:bis|und|to|and|[-–])\s*(?P<end>"+NUM+r"))?\s+(?:lokale |local )?"+UNIT+r"\b",re.I)
GLOBAL=r"weltweit|global|worldwide|international|konzern|group|across the world"
UNSAFE=(r"werden|zukünftig|sollen|geplant|ehemal|künftig|nicht\b|\bkein|currently seeking|will employ|"
        r"andere[nr]? (?:firma|unternehmen)|another (?:company|employer)|vertriebsgespräch|kein|kund\w*|client|partner|stand 20\d\d|20\d\d\b|förder|berechtigt|zuschuss|recruit|suchen|"
        r"beispiel|example|previously|früher|new jobs|vacanc|neue? |hiring|prognose|supplier|proposed|"
        r"standorte? in .{2,25} und |(?:and|und) [A-Z][a-z]+ (?:zusammen|combined)|angestrebt|üblicherweise|durchschnitt|Kriterien|können|erwartet|Schwellenwert|Branche|Umsatz")


def integer(s):
    return int(re.sub(r"[.,\s]","",s))


# Closed city presets cannot recognize every neighbouring town. Keep jointly
# reported figures out of the local minimum even if only one town is known.
SHARED=re.compile(r"\b(?:zusammen|insgesamt an|combined|between both|across both)\b|"
                  r"\b(?:[Ii]n|[Aa]t|[Ss]tandort|[Ss]ite) [A-ZÄÖÜ][\w.-]+"
                  r"(?:, | (?:und|and|sowie|&|/) )(?:in |at )?[A-ZÄÖÜ][\w.-]+\b")


def classify(line,local,put):
    matches=list(STAFF.finditer(line))
    for m in matches:
        if re.search(r"\d\s+$",line[:m.start()]) or re.match(r"\s*(?:FTE|Vollzeitäquivalente)",line[m.end():],re.I):
            continue
        if re.search(r"(?i)\b(?:FTE|Vollzeitäquivalente|full.time equivalents?)\b",line):
            continue
        mod=(m["mod"] or "").casefold()
        n=integer(m["n"])
        end=integer(m["end"]) if m["end"] else None
        if not n or n>1000000 or (end is not None and not n<=end<=1000000):
            continue
        scope="unclear"
        field="workforce"
        if re.search(r"kapazität|capacity|desk|plätze|raum für|platz für|space for|fits up to|seats|ausgelegt für",line,re.I):
            scope="capacity"
        elif re.search(r"täglich|daily|per day|jeden tag|anwesen|vor ort an|on (?:mondays|tuesdays)|come in",line,re.I):
            scope="attendance"
        elif re.search(GLOBAL,line,re.I):
            field,scope="global","global"
        elif re.search(r"deutschlandweit|bundesweit|in (?:ganz )?Deutschland|in Germany|nationwide",line,re.I):
            scope="national"
        elif SHARED.search(line) or re.search(r"region|metropol|standorten|offices|locations|standorte |mehrere|across .+ sites",line,re.I):
            scope="regional / multiple sites"
        elif local:
            field="local"
            scope="site" if re.search(r"standort|niederlassung|site|büro|office|werk\b|branch",line,re.I) else "city"
        team=bool(re.search(r"\b(?:team|abteilung|department|support unit|seine|ihre|his|her|product development|entwicklungsteam)\b",line,re.I))
        if end is not None:
            kind,lo,hi="range",n,end
        elif mod in ("über","mehr als","more than","over","mindestens","at least"):
            kind,lo,hi="minimum",n+int(mod not in ("mindestens","at least")),None
        elif mod in ("knapp","fast","weniger als","less than","fewer than","nearly","almost","up to","bis zu","höchstens"):
            kind,lo,hi="maximum",None,n-int(mod not in ("up to","bis zu","höchstens"))
        elif mod:
            kind,lo,hi="approximate",None,None
        else:
            kind,lo,hi="exact",n,n
        if team:
            if kind=="exact":
                kind="subset"
            scope="local team" if field=="local" else scope+" team"
        risky=bool(field=="workforce" or len(matches)>1 or re.search(UNSAFE,line,re.I)
                   or (m["end"] and mod) or re.search(r"\d\s*(?:[+/]|oder|or)\s*$",line[:m.start()]))
        reason=f"{scope} · {kind} · direct wording"
        if team:
            reason+=". Team only. No site total inferred"
        if risky:
            reason+=". Check scope, tense or multiple quantities"
        put(field,m[0],m[0],reason,risky,scope=scope,kind=kind,subset=team,lower=lo,
            upper=None if team else hi,reported_upper=hi,approximate=n if kind=="approximate" else None,
            exact_site=n if scope=="site" and kind=="exact" else None,
            estimate=kind!="exact" or team, independent=not risky)


WORDS=("null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn zwanzig",
       "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty")
SMALL={word:i for names in WORDS for i,word in enumerate(names.split())}
SPELLED=re.compile(r"\b(?:rund|etwa|circa|around|about|approximately)\s+("+"|".join(SMALL)+r")\s+"+UNIT+r"\b",re.I)


def company_size(line,domain,put):
    from .discovery import norm
    m=SPELLED.search(line)
    if m and (norm(domain.split(".")[0]) in norm(line) or re.search(r"(?i)\b(?:wir|we)\b",line)):
        put("company_staff",m[0],m[0],"Approximate company total, no local allocation",
            bool(re.search(UNSAFE+r"|am standort|in der niederlassung|team |at our office",line,re.I)),
            scope="company",approximate=SMALL[m[1].casefold()],kind="approximate",independent=True)


def report(text,profile,row,city,emit):
    """Read an employee table only when one employer and one site are explicit."""
    from .discovery import norm
    from .context import other_employer
    header=row["title"]+" "+text[:175]
    if not re.search(r"(?i)bericht|report|umwelterklärung|environmental statement",header):
        return
    year=re.search(r"\b20\d\d\b",header)
    if not year or int(year[0])>int(row["retrieved"][:4]):
        return
    name=profile.get("legal") or profile.get("name")
    if not name or norm(name) not in norm(text):
        return
    operator=re.search(r"\b("+re.escape(name)+r" (?:SE|AG|GmbH)) Standort "+city,text[:240])
    if not operator and other_employer(text,profile):
        return
    site=re.search(r"(?i)(?:standort|site)\s+"+city,text)
    if not site or re.search(r"\b(?:Standort|Site) (?!Der Standort|"+city+r")[A-ZÄÖÜ][\w-]{2,}\b",text):
        return
    table=re.compile(r"(?i)\b(?:Anzahl (?:der )?(?:Mitarbeiter(?:innen)?|Beschäftigten)|number of employees)"
                     r"[ :]+(?:(ca\.?|rund|approximately|about) )?("+NUM+r")(?P<note> [1-9])?(?=\s*(?:•|\uf0b7|$))")
    for match in table.finditer(text):
        before=text[max(0,match.start()-170):match.start()]
        if operator and other_employer(text[:240]+" "+before,dict(profile,legal=operator[1])):
            continue
        if not re.search(r"(?i)standort in zahlen|site in figures|(?:standort|site)\s+"+city,before):
            continue
        if re.search(r"(?i)umsatz|EUR|weltweit|konzern|FTE|Vollzeitäquivalent|prognose|geplant|million",before):
            continue
        count=integer(match[2])
        if not 0<count<=1000000:
            continue
        # A report edition is not a census date. Never silently turn it into a current floor.
        value=match[0].removesuffix(match["note"] or "")
        emit("local",value,value,before+match[0],
             "Site employee table. Report edition only, measurement date unknown. No current floor."+
             (" Detached footnote, check definition." if match["note"] else ""),
             scope="site",footnote=(match["note"] or "").strip() or None,
             kind="reported approximation" if match[1] else "reported headcount",
             lower=None,upper=None,approximate=count if match[1] else None,reported=count,
             report_year=int(year[0]),unit="employees",site_evidence=site[0],employer=name,
             measurement_date=None,independent=True,estimate=True)


def indicators(claims):
    """Keep unit-bearing clues visible even when ineligible for a headcount floor."""
    seen=set()
    result=[]
    for c in claims:
        scope=c.get("scope","")
        if c["field"] not in ("capacity","workforce","local","global","company_staff","archive_staff","co_tenant"):
            continue
        if c["field"]=="co_tenant":
            kind="separate employer"
        elif c["status"]=="conflict":
            kind="conflicting estimates"
        elif c["field"]=="archive_staff":
            kind="historical external clue"
        elif c.get("unit")=="FTE":
            kind="full-time equivalents"
        elif scope=="capacity" or c["field"]=="capacity":
            kind="workplace capacity"
        elif "multiple" in scope:
            kind="multiple sites"
        elif c["field"] in ("company_staff","global") or scope=="national":
            kind="company or broader total"
        elif c.get("report_year") or c.get("measurement_date"):
            kind="historical site report"
        elif scope=="site" and c["status"]!="supported":
            kind="unverified site mention"
        elif scope=="site":
            kind="single-site "+str(c.get("kind","estimate"))
        else:
            kind=scope or "unknown"
        signature=(c["url"],kind,c["value"])
        if signature in seen:
            continue
        seen.add(signature)
        result.append(dict(type=kind,unit=c.get("unit") or ("capacity" if scope=="capacity" else "people"),
            location=c.get("site_evidence") or scope,value=c["value"],url=c["url"],ref=c["ref"],
            reported=c.get("measurement_date") or c.get("report_year"),context_year=c.get("context_year"),published=c.get("published"),
            retrieved=c["retrieved"],method=c["reason"],status=c["status"]))
    return result
