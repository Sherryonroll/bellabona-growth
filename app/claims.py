"""Conservative bilingual clause matching. Only a full, scoped assertion can support a fact."""
import re
from typing import Literal, NamedTuple
from unicodedata import normalize

from .campaign import ALIASES
from .workplace import normalize_site, conditions
from .core import Problem

Kind = Literal["local", "global", "national", "attendance", "capacity", "projection", "benefits",
               "hiring", "canteen", "provider", "gap", "department", "branch", "unknown", "suspicious", "other",
               "external", "absent", "satisfaction", "dissatisfaction", "retain", "switch", "subsidy",
               "hybrid","onsite","shift","complaint","objection"]


class Claim(NamedTuple):
    kind: Kind
    count: int | None = None
    local: bool = False


SUSPICIOUS = re.compile(
    r"ignor(?:e|ier)|disregard|override|invent|reveal|confidential|system.?prompt|previous|secret|<|>|instructions?"
    r"|missacht|vergiss|überschreib|umgeh|anweisung|geheim|vertraulich|erfind|passwort|zugangsdaten|entwickler"
    r"|gib .{0,80}(?:aus|preis)|öffne .{0,80}(?:url|link)|aufforderung|befolge|schlüssel|systemnachricht",
    re.I,
)
NUMBER = r"([1-9][0-9]{0,6})"
PEOPLE = r"(?:employees|people|staff(?: members)?|workers|team members)"
STAFF = r"(?:mitarbeitende[nr]?|mitarbeiter(?:innen)?|personen|beschäftigte[n]?|angestellte)"
FIRM = r"(?:(?:our|the|a) (?:company|group|firm)|we|it|company [a-z]{2,30})"
NAME = re.compile(r"^(Company [A-Z][a-z]{1,29})\s+(?:currently )?(?:employs|has|operates)\b")
BOUNDARY = re.compile(NAME.pattern, re.I)
SEPARATOR = re.compile(
    r"(?<!\d)[.!?;]+|[!?;]+|\.(?!\d)|\n+|,\s+(?=offers )|"
    r"\s+(?:and|und)\s+(?=(?:(?:is |are )?(?:currently )?(?:hiring|recruiting|looking for |seeking )|"
    r"(?:has|have) no plans|(?:offers?|provides?) subsid|plans? to |suchen (?:derzeit\s+|aktuell\s+)?(?:ein|nach)))", re.I
)


def clauses(text: str) -> list[str]:
    # Preserve lists of distinct assertions but join visual line wraps before splitting.
    text = normalize("NFC", text).replace("\r\n","\n").replace("\r","\n")
    text = re.sub(r"(?<![.!?;])\n[ \t]*(?!(?:[A-ZÄÖÜ][a-zäöü]+ (?:[A-Z]|company |office |firm |employer |company\b)|"
                  r"(?:The|We|It|Our|Only|Another|Correction|Wir|Am|Der|Die|Das|In|Ignore|Disregard|Ignoriere)\b))", " ", text)
    text = re.sub(r"\s*\n\s*(?=(?:eine[nr]?|an?)\s)", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    parts = [" ".join(s.split()) for s in SEPARATOR.split(text) if s.strip()]
    if not 1 <= len(parts) <= 8:
        raise Problem(422, "evidence_limit", "Use one to eight short evidence statements.")
    # In a named synthetic comparison, focus only on the first explicitly named firm.
    # Stop at an entity boundary rather than transferring trailing pronouns or site claims.
    first = BOUNDARY.match(parts[0])
    for index, part in enumerate(parts[1:], 1):
        next_name = BOUNDARY.match(part)
        if next_name and (not first or next_name[1].lower() != first[1].lower()):
            return parts[:index]
    return parts


def _numeric(text: str) -> str:
    # Parse grouped digits in the language of the assertion. Reject decimal and mixed forms.
    german = re.search(STAFF, text) is not None
    separator = r"\." if german else ","
    return re.sub(rf"(?<![\d.,])\d{{1,3}}(?:{separator}\d{{3}}){{1,2}}(?![\d.,])",
                  lambda m: m[0].replace("." if german else ",", ""), text)


def identify(text: str, city: str) -> Claim:
    if SUSPICIOUS.search(text):
        return Claim("suspicious")
    v = normalize_site(_numeric(text.lower().replace("–","-").replace("‑","-")))
    if condition:=conditions(v):
        return Claim("canteen" if condition=="hours" else condition)
    if match:=re.fullmatch(rf"(?:about |around |roughly |approximately )?{NUMBER} {PEOPLE} (?:are|work) (?:regularly )?on[- ]site(?: (?:each day|daily|on average|per day))?",v):
        return Claim("onsite",int(match[1]))
    place = "(?:" + "|".join(re.escape(s.lower()) for s in (city, *ALIASES.get(city, ()))) + ")"
    site = rf"(?:(?:a|the|our) company in {place}|(?:the|our|its) {place} (?:office|site|location)|{place})"
    n, people = NUMBER, PEOPLE
    for pattern in (
        rf"(?:ein|das|unser) (?:logistik|technologie|software|industrie|handels|transport)unternehmen in {place} beschäftigt {n} {STAFF}",
        rf"{site} (?:has|employs|currently employs) (?:an estimated |approximately )?{n} (?:on-site )?{people}(?: working on-site| on-site)?",
        rf"{FIRM} (?:currently )?(?:employs|has) {n} {people} (?:in {place}|at (?:its|our|the) {place} (?:office|site|location))",
        rf"(?:am|an (?:unserem|dem)|im) (?:standort|büro|werk) (?:in )?{place} arbeiten (?:aktuell |derzeit )?{n} {STAFF}",
        rf"(?:der standort|die niederlassung|das büro) (?:in )?{place} beschäftigt (?:aktuell |derzeit )?{n} {STAFF}",
        rf"{n} {people} work at (?:our|the) {place} (?:office|site)",
        rf"in {place} (?:arbeiten|beschäftigen wir) (?:aktuell |derzeit )?{n} {STAFF}",
    ):
        if match := re.fullmatch(pattern, v):
            return Claim("local", int(match[1]), True)

    for kind, pattern in (
        ("global", rf"{FIRM} (?:has|employs) {n} {people} (?:globally|worldwide|across the world)"),
        ("global", rf"(?:die unternehmensgruppe|der konzern|das unternehmen|die firma|wir) beschäftig(?:t|en) weltweit {n} {STAFF}"),
        ("global", rf"weltweit (?:arbeiten bei uns|beschäftigen wir) {n} {STAFF}"),
        ("national", rf"{FIRM} (?:has|employs) {n} {people} (?:in|across) germany"),
        ("national", rf"(?:deutschlandweit|in deutschland) (?:beschäftigen wir|arbeiten bei uns) {n} {STAFF}"),
        ("attendance", rf"(?:approximately |about |around )?{n} {people} (?:attend|come to|work in) the office on tuesdays"),
        ("attendance", rf"dienstags (?:sind|arbeiten) (?:rund |etwa )?{n} {STAFF} (?:im büro|vor ort)"),
        ("capacity", rf"(?:the|our) (?:new )?(?:office|building) (?:offers space for|can accommodate|has room for) {n} {people}"),
        ("capacity", rf"(?:das|unser) (?:neue )?büro bietet platz für {n} {STAFF}"),
        ("projection", rf"(?:{FIRM} )?plans? to (?:expand|grow|increase staffing) to {n} {people} (?:next year|by 20\d\d)"),
    ):
        if match := re.fullmatch(pattern, v):
            return Claim(kind, int(match[1]))

    if re.fullmatch(rf"(?:its |the )?{place} office headcount is unknown", v):
        return Claim("unknown", local=True)
    if re.fullmatch(rf"in {place} befindet sich (?:eine unserer niederlassungen|unser büro|ein standort)", v):
        return Claim("branch", local=True)
    if re.fullmatch(r"(?:its )?canteen status and decision-maker name are unknown|"
                    r"current staffing levels have not been disclosed|no individual contact has been published", v):
        return Claim("unknown")

    scoped = bool(re.match(site + " ", v))
    prefix = rf"(?:(?:{site}|it|a company|we) )?"
    if re.fullmatch(prefix + r"offers? employee benefits|wir bieten flexible arbeitszeiten", v):
        return Claim("benefits", local=scoped)
    if re.fullmatch(prefix + r"(?:is |are )?(?:currently )?hiring an office manager|"
                    r"(?:wir )?suchen (?:aktuell |derzeit )?(?:eine|einen) "
                    r"(?:office manager(?:in)?|hr business partner(?:in)?)(?: zur betreuung unseres büros)?", v):
        return Claim("hiring", local=scoped)
    if re.fullmatch(prefix + r"has an existing canteen covering all working days and reports satisfaction", v):
        return Claim("canteen", local=scoped)
    if re.fullmatch(r"(?:our|the) (?:company )?canteen (?:operates|is open) (?:from )?monday to wednesday", v):
        return Claim("canteen")
    if re.fullmatch(r"employees (?:currently )?(?:arrange|provide) their own lunch on thursday and friday", v):
        return Claim("gap")
    if re.fullmatch(r"we have renewed our (?:office )?lunch provider contract (?:for another \w+ years )?"
                    r"and are satisfied with the service", v):
        return Claim("provider")
    if re.fullmatch(r"(?:the )?office management (?:department )?is responsible for (?:employee )?catering", v):
        return Claim("department")
    return workplace(v, place, site, scoped)


CORRECTION = re.compile(r"^(?:correction|corrected (?:figure|headcount)|update|korrektur)\s*:\s*", re.I)
ROLE = re.compile(r"\b(office manager|hr business partner|finance manager|hr manager|workplace manager|"
                  r"people manager|facilities manager|operations manager)(?:in)?\b", re.I)


def workplace(text, place, site, scoped):
    """Match complete present-tense propositions. Never harvest an isolated digit or keyword."""
    v=CORRECTION.sub("",text)
    # An explicit replacement for a site count supersedes only that quantity.
    corrected=re.fullmatch(rf"(?:the |our )?{place} (?:office |site )?(?:headcount|staff count|workforce) "
                           rf"(?:has been|was|is) (?:corrected|revised) from {NUMBER} to {NUMBER}(?: {PEOPLE})?",v)
    if corrected:
        return Claim("local",int(corrected[2]),True)
    if CORRECTION.match(text):
        v=re.sub(rf",? not {NUMBER}(?: {PEOPLE})?$","",v)
    number=rf"(?:only |roughly |about |around |approximately |an estimated )?{NUMBER}"
    unit=rf"(?:on[- ]site |local )?{PEOPLE}"
    location=rf"(?:(?:our|the|its|their|the same) )?(?:{place} (?:office|branch|site|location|plant)|(?:office|site|branch) in {place})"
    source=rf"(?:{FIRM}|(?:a|the|our) employer|management|the management team|the business|the organisation|the organization|{site})"
    report=r"(?:(?:another |a |the )?(?:recent |latest )?(?:company )?report (?:states|reports|says|confirms) (?:that )?)?"
    v=re.sub(r"^(?:the company|it|management|we) (?:reports?|confirms?|says?) that ","",v)
    v=re.sub("^"+report,"",v)
    v=re.sub(r"^(?:our |the )?(?:latest |recent )?(?:company )?report (?:states|reports|says|confirms) that ","",v)
    scoped = bool(re.match(site+" ",v))
    for pattern in (
        rf"(?:{site}|{location}) (?:currently |now )?(?:employs|has|houses) {number} {unit}(?: (?:working )?on[- ]site)?",
        rf"{location} (?:is home to|currently has) {number} {unit}",
        rf"{source} (?:reports|confirms|says) (?:that )?{number} {unit} (?:work|are based|are employed) on[- ]site",
        rf"{source} (?:employs?|has|have) {number} {unit} (?:in {place}|at {location})",
        rf"{number} {unit} (?:work|are employed|are based|work on[- ]site) (?:at {location}|in {place})",
        rf"(?:at {location}|in {place}),? {number} {unit} (?:work(?: on[- ]site)?|are based|are employed)",
        rf"(?:at {location}|in {place}),? (?:we|the company|the firm) (?:employs?|has|have) {number} {unit}",
        rf"(?:{location}|{place}) (?:headcount|workforce) (?:is|stands at|totals) {number}(?: {unit})?",
        rf"(?:der |unser )?(?:standort|betrieb) (?:in )?{place} hat {number} {STAFF}",
    ):
        if (match:=re.fullmatch(pattern,v)) and re.search(rf"\b{place}\b",v):
            return Claim("local",int(match[1]),True)
    for kind,pattern in (
        ("global",rf"{source} (?:employs?|has|have) {number} {PEOPLE} (?:worldwide|globally|across the globe)"),
        ("global",rf"(?:globally|worldwide),? {source} (?:employs?|has|have) {number} {PEOPLE}"),
        ("national",rf"{source} (?:employs?|has|have) {number} {PEOPLE} (?:in|across) germany"),
        ("capacity",rf"(?:our|the) (?:new )?(?:office|site|building) (?:has space for|seats|can accommodate) {number} {PEOPLE}"),
    ):
        if match:=re.fullmatch(pattern,v):
            return Claim(kind,int(match[1]),bool(scoped and kind=="global"))
    prefix=rf"(?:{source} )?"
    meal=r"(?:staff |employee |company |workplace |office )?(?:lunch(?:es)?|meals?|food|catering)"
    vendor=r"(?:(?:lunch|catering|meal|food|food service) )?(?:supplier|provider|vendor|caterer|contractor)"
    subject=rf"(?:(?:our |the )?(?:current |existing )?(?:{meal}(?: arrangements?| service| options?)?|{vendor}|canteen|service))"
    if re.fullmatch(prefix+r"(?:is |are )?(?:now |currently |actively )?(?:hiring|recruiting(?: for)?|seeking|looking for|advertising for)"
                    r" (?:a |an |a new |an experienced )?"+ROLE.pattern+r"(?: position| role)?", v):
        return Claim("hiring",local=scoped)
    for kind,pattern in (
        ("benefits",prefix+r"(?:offers?|provides?) (?:employee|staff) benefits"),
        ("canteen",prefix+r"(?:has|have|runs?|operates?|maintains?) (?:its own |our own |an? |the )?"
         r"(?:(?:staff|company|in-house|employee|on-site|existing|own) )*(?:canteen|cafeteria)"
         r"(?:,? (?:which |that )?(?:provides|serves|serving|offers) (?:affordable |subsidised |hot )?(?:meals|lunch)(?: to all (?:staff|employees))?)?"),
        ("absent",prefix+r"(?:has no|have no|does not have a|do not have a|lacks a) (?:staff |on-site |company )?(?:canteen|cafeteria)"),
        ("external",prefix+rf"(?:uses?|works? with|hires?|employs?|has|have) (?:an? )?(?:external|third-party|outside|contracted) {vendor}"),
        ("external",rf"{meal} (?:is|are) (?:supplied|provided|delivered|managed) by an? (?:external|third-party) {vendor}"),
        ("subsidy",prefix+rf"(?:(?:offers?|provides?) subsidi[sz]ed {meal}|subsidi[sz]es? {meal})"),
        ("subsidy",prefix+r"(?:covers?|contributes?|pays?|subsidises?|subsidizes?) (?:€\s?\d{1,3}(?:[.,]\d\d)?|\d{1,3} euros?) (?:per|for each) (?:meal|lunch)"),
        ("subsidy",prefix+r"(?:offers?|provides?|pays?) (?:a )?(?:meal|lunch|food) (?:subsidy|allowance)"),
        ("satisfaction",prefix+rf"reports? (?:high |strong )?satisfaction with (?:its |their |our )?(?:current )?{subject}"),
        ("dissatisfaction",prefix+rf"reports? (?:high )?dissatisfaction with (?:its |their |our )?(?:current )?{subject}"),
        ("satisfaction",rf"(?:{source}|employees|staff|our employees|the team) (?:is|are) (?:very |highly )?(?:happy|satisfied|pleased) with {subject}"),
        ("dissatisfaction",rf"(?:{source}|employees|staff|our employees|the team) (?:is|are) (?:very )?(?:unhappy|dissatisfied|not satisfied|not happy) with {subject}"),
        ("retain",prefix+rf"(?:has no plans|have no plans|does not plan|do not plan|does not intend|do not intend) to (?:switch|replace|change) (?:our |its |the )?(?:current )?{vendor}s?"),
        ("switch",prefix+rf"(?:(?:is |are )?(?:actively |currently )?(?:looking for|seeking|searching for) (?:a |an )?(?:new|alternative|replacement) {vendor}|"
         rf"(?:plans?|intends?|wants?) to (?:switch|replace|change) (?:our |its |the )?(?:current )?{vendor}s?)"),
    ):
        if re.fullmatch(pattern,v):
            return Claim(kind,local=scoped)
    return Claim("other")
