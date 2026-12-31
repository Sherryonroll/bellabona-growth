"""Anchored phrases for site descriptors and working conditions."""
import re

SECTOR = (r"(?:logistics|freight|software|tech(?:nology)?|manufacturing|pharmaceutical|retail|"
          r"engineering|transport|industrial|automotive|e-commerce|financial services|professional services|"
          r"consulting|media|construction|food processing|healthcare|insurance|distribution|biotech|IT)")


def normalize_site(v):
    # Remove only a known sector in a subject noun phrase. Never strip qualifiers or negations.
    return re.sub(rf"^(a|an|the|our) (?:{SECTOR} )?(?:company|firm|business|enterprise|employer)\b",
                  lambda m:("a" if m[1]=="an" else m[1])+" company", v, flags=re.I)


def closing(text):
    match=re.search(r"\b(\d{1,2})(?::([0-5]\d))? *(am|pm|uhr)?$",text.lower())
    if not match:
        return None
    h,m,period=match.groups()
    h=int(h)
    if period in ("am","pm"):
        if not 1<=h<=12:
            return None
        h=h%12+(12 if period=="pm" else 0)
    if h>23 or not (period or m):
        return None
    return f"{h:02}:{m or '00'}"


def conditions(v):
    kitchen=r"(?:(?:our|the|a|an|its|their) )?(?:(?:staff|company|employee|in-house|own) )?(?:canteen|cafeteria)"
    operator=r"(?:(?:the company|it|we|our company) (?:operates?|runs?|has|have) )?"
    if closing(v) and re.fullmatch(
        rf"(?:{operator}{kitchen}(?:,? (?:that|which))? (?:closes|stops serving lunch) at|"
        r"(?:unsere|die) (?:betriebs)?kantine schließt um) \d{1,2}(?::\d\d)? *(?:am|pm|uhr)?",v):
        return "hours"
    shift=r"(?:evening|late|night|second|afternoon) shifts?"
    worker=rf"(?:(?:employees|workers|staff|colleagues) (?:working |on )(?:the )?{shift}|{shift} (?:workers|employees|staff))"
    if re.fullmatch(rf"{worker} (?:have |often )?(?:complained|complain) about (?:limited|inadequate|poor|no|a lack of) (?:food|meal|lunch|dining) (?:options|choices|coverage|availability)",v):
        return "complaint"
    for kind,pattern in (
        ("shift",rf"(?:{worker}|{shift}) (?:have|has) (?:limited|no|few) (?:food|lunch|meal|catering) (?:options|coverage|choices)"),
        ("shift",r"(?:die )?(?:spät|nacht|früh)schicht hat keine (?:verpflegung|essensangebote|kantine)"),
        ("hybrid",r"(?:we|employees|our (?:team|employees|staff)|staff) (?:work|are working) (?:hybrid|(?:in |on |under )?a hybrid (?:working |work )?(?:model|schedule|pattern))"),
        ("hybrid",r"(?:the company|we|our company) (?:uses?|offers?|has|have) (?:a )?hybrid (?:working|work|schedule|model)"),
        ("hybrid",r"(?:wir|die mitarbeitenden|unsere mitarbeiter) arbeiten (?:derzeit )?hybrid"),
        ("objection",r"(?:(?:the |our )?(?:lunch|meals?|price|offer|catering) (?:is|are|seems?) too (?:expensive|high|costly)|(?:we|the company) (?:have|has) no budget for (?:lunch|catering))"),
        ("objection",r"(?:(?:das|der) (?:mittagessen|angebot|preis) ist zu (?:teuer|hoch)|wir haben kein budget für (?:mittagessen|verpflegung))"),
        ("external",r"(?:wir|unsere mitarbeiter) (?:nutzen|haben) (?:einen )?externen (?:caterer|anbieter|lieferanten)"),
        ("canteen",r"wir (?:haben|betreiben) (?:eine |unsere )?(?:eigene )?(?:betriebs)?kantine"),
        ("absent",r"wir haben keine (?:betriebs)?kantine"),
        ("subsidy",r"wir (?:bezuschussen|subventionieren) (?:das |unser )?(?:mittagessen|essen|verpflegung)"),
        ("switch",r"wir suchen (?:aktiv |derzeit )?(?:einen )?(?:neuen|alternativen) (?:caterer|cateringanbieter|essensanbieter|lieferanten)"),
        ("retain",r"wir (?:wollen|möchten|werden) (?:den |unseren )?(?:anbieter|caterer|lieferanten) nicht wechseln"),
        ("dissatisfaction",r"(?:die |unsere )?(?:mitarbeitenden|mitarbeiter|angestellten) sind mit (?:dem |der )?(?:mittagessen|kantine|caterer|verpflegung) (?:unzufrieden|nicht zufrieden)"),
        ("satisfaction",r"(?:die |unsere )?(?:mitarbeitenden|mitarbeiter|angestellten) sind mit (?:dem |der )?(?:mittagessen|kantine|caterer|verpflegung) zufrieden"),
    ):
        if re.fullmatch(pattern,v):
            return kind

