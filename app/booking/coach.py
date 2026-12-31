"""Local cues for the operator. They do not control hosted speech."""
import re
from collections import defaultdict

from ..voice.context import topic
from ..voice.evidence import identify, normalized, stop_reason, UNTRUSTED


def coach(turns,persona):
    facts=identify(turns)
    f=facts.facts
    questions=defaultdict(list)
    for n,t in enumerate(turns,1):
        s=normalized(t.content)
        if t.role=="user" and stop_reason(s):
            break
        if t.role!="agent" or UNTRUSTED.search(s):
            continue
        if re.search(r"\b(?:day of (?:the )?week|weekday|what day .*fall|can't calculate)\b",s):
            key="weekday"
        elif "?" in t.content:
            key=topic(s)
            if not key:
                key=next((k for k,pat in [("budget","budget|spend"),("authority","decides|approv"),
                    ("employees","how many (?:people|colleagues).*total|company size"),
                    ("attendance","usually there|in person")] if re.search(pat,s)),None)
        else:
            key=None
        if key:
            questions[key].append(n)
    repeats={k:v for k,v in questions.items() if len(v)>1}
    if facts.stopped:
        return dict(repeats=repeats,action="Declined. Close without follow-up.")
    if any(len(v)>=3 for v in repeats.values()):
        action="Stop repeating the question. Keep the preference unresolved for human verification."
    elif repeats:
        action="Offer one concrete choice, then leave unresolved details for review."
    elif f.get("satisfaction",{}).get("value") in ("happy","satisfied") and not facts.gap:
        action="Respect the current arrangement. Verify any unmet need before proceeding."
    elif facts.tasting or facts.demo:
        action="Check the requested appointment and operational feasibility. Do not promise delivery."
    elif facts.price and not f.get("budget"):
        action="Ask about the target per-person budget."
    elif facts.later and not f.get("expected"):
        action="Ask how many colleagues on that shift would order a meal."
    elif facts.later:
        action="Verify the service nights and meal window before suggesting a pilot."
    else:
        action={"Finance Manager":"Check subsidy, uptake and budget approval.",
                "HR Manager":"Explore voluntary participation and access across teams.",
                "Office Manager":"Check shared office days and collection responsibilities.",
                "Facilities Manager":"Check coverage and site constraints."}.get(persona,"Verify who evaluates a pilot.")
    return dict(repeats=repeats,action=action)

