"""Conservative bilingual clause matching. Only a full, scoped assertion can support a fact."""
import re
from typing import Literal, NamedTuple
from unicodedata import normalize

from .campaign import ALIASES
from .core import Problem

Kind = Literal["local", "global", "national", "attendance", "capacity", "projection", "benefits",
               "hiring", "canteen", "provider", "gap", "department", "branch", "unknown", "suspicious", "other"]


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
    r"\s+(?:and|und)\s+(?=(?:is (?:currently )?hiring|plans? to |suchen (?:derzeit\s+|aktuell\s+)?(?:ein|nach)))", re.I
)


def clauses(text: str) -> list[str]:
    # Preserve source breaks except within a wrapped determiner phrase.
    text = re.sub(r"\s*\n\s*(?=(?:eine[nr]?|an?)\s)", " ", normalize("NFC", text))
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
    v = _numeric(text.lower())
    place = "(?:" + "|".join(re.escape(s.lower()) for s in (city, *ALIASES.get(city, ()))) + ")"
    site = rf"(?:(?:a|the|our) company in {place}|(?:the|our|its) {place} (?:office|site|location)|{place})"
    n, people = NUMBER, PEOPLE
    for pattern in (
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
    return Claim("other")
