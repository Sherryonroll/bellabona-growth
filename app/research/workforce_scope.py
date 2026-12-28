"""Supervised observation taxonomy, independent of formal staffing eligibility."""
from .prospect import evidence


LABELS = {
    "A": "Verified current site count",
    "B": "Recent official site estimate",
    "C": "Historical official site observation",
    "D": "Undated directory site indication",
    "E": "City or multiple locations",
    "F": "Company or group total",
    "G": "Capacity",
    "H": "Local FTE",
    "I": "Conflicting or unreliable",
    "J": "Unknown",
}


def classify(claim, asof):
    if not evidence(claim) or type(claim.get("count")) is not int or claim["count"] < 1:
        return "J"
    if claim.get("conflict"):
        return "I"
    scope = claim.get("scope")
    if scope != "site":
        return {"city":"E", "multi":"E", "company":"F", "group":"F",
                "capacity":"G", "fte":"H"}.get(scope, "J")
    day = claim.get("measured")
    if not claim.get("associated"):
        return "J"
    if not day:
        return "D" if claim.get("directory") and claim.get("explicit") else "J"
    if not claim.get("official"):
        return "J"
    age = (asof-day).days
    if age < 0:
        return "I"
    if age > 365:
        return "C"
    if claim.get("approximate"):
        return "B"
    return "A" if claim.get("verified") else "J"


def review(facts, claim, asof):
    """Allow a reviewed D estimate into the research funnel without staffing points."""
    code = classify(claim, asof)
    provisional = bool(code == "D" and claim["count"] >= facts["minimum"]
                       and claim.get("perimeter_reviewed") and facts.get("resolved")
                       and facts.get("local") and evidence(facts.get("address"))
                       and claim["url"] != facts["address"]["url"]
                       and not facts.get("conflict") and not facts.get("excluded"))
    return dict(facts, basis=LABELS[code], directory_priority=provisional,
                directory_ref=claim if provisional else None)
