"""Render commercial interpretation separately from traceable prospect statements."""
from .evidence import Evidence


def focus(e: Evidence):
    if e.refused or e.stopped:
        return "stop"
    if e.gap and not e.infrequent:
        return "gap"
    if e.price or e.contribution:
        return "budget"
    return "canteen" if e.canteen or e.possible_canteen else "discovery"


def commercial(e: Evidence):
    path = focus(e)
    opportunity, action = {
        "stop": ("Closed on refusal. No further outreach.", "Close the simulation and review the stop."),
        "gap": ("A separate meal option may help people who miss canteen hours.",
                "Check affected shifts and attendance before discussing a tasting."),
        "budget": ("Participation may depend on the employee share of meal costs.",
                   "Clarify the employer contribution and budget owner. Avoid quoting unsupported prices."),
        "canteen": ("An existing canteen is in place. Unmet demand is unknown.",
                    "Check for uncovered days or shifts before proposing an alternative."),
        "discovery": ("There is not enough evidence of unmet meal demand.",
                      "Review the missing facts with the role-player before drawing conclusions.")
    }[path]
    if e.home and path != "stop":
        opportunity = "A convenient alternative to packed lunches could be worth testing. Bringing food from home does not establish dissatisfaction."
    if e.infrequent and path != "stop":
        opportunity += " Occasional shifts are weak evidence of recurring demand."
    f=e.facts
    if path!="stop" and (f.get("provider") or f.get("switching")):
        opportunity=("A supplier review could address the reported food or service issue."
                     if f.get("pain") else "Check whether changing suppliers would improve the current arrangement.")
        action="Check menu fit, participation and employee cost before proposing a change."
    if path!="stop" and f.get("expected"):
        action = "Verify service days and any unresolved employee costs."
    if e.accepted and not e.refused:
        action = "Verify the simulated agreement and full Berlin date and time. No booking was made."
    missing = [label for label,value in (
        ("Total employees",e.employees), ("Office attendance",e.attendance),
        ("Meal arrangements",e.canteen or e.home or e.restaurants or f.get("provider") or f.get("arrangement") or e.cook), ("Expected meal participation",f.get("expected")),
        ("Uncovered shifts",e.gap or e.restaurants),
        ("Employer contribution",e.contribution or f.get("contribution")), ("Expressed interest",e.interest or e.accepted or e.stopped or e.refused), ("Budget amount",f.get("budget")), ("Decision authority",f.get("authority"))) if not value]
    if e.possible_canteen and not e.canteen:
        missing.append("Confirm canteen wording and hours")
    if e.date and not e.year:
        missing.append("Appointment year")
    summary = []
    if e.employees:
        summary.append(f"{e.employees} employees")
    if e.attendance:
        summary.append(f"{e.attendance} on site"+(" across shifts" if f.get("shift_scope") else ""))
    if e.canteen:
        summary.append("existing canteen")
    if e.home:
        summary.append("food from home" if f.get("dinner") else "packed lunches")
    if e.interest and e.tasting and not f.get("interest"):
        summary.append("tasting interest")
    if e.gap:
        summary.append("coverage gap reported")
    if e.price:
        summary.append("price objection")
    if e.contribution:
        summary.append("employer contribution discussed")
    for key,label in (("provider","external lunch provider"),("switching","exploring alternatives"),("menu","menu requested")):
        if f.get(key):
            summary.append(label)
    for key in ("frequency","pain","cuisine","meal","price","expected"):
        if f.get(key) and not (key=="price" and e.price):
            summary.append(f"{key.title()} · {f[key]['value']}")
    if f.get("interest"):
        summary.append(f["interest"]["value"]+" interest")
    if e.refused or e.stopped:
        summary.append("role-player declined")
    question = ("How many colleagues would choose a provided lunch on a typical office day?"
                if not e.participation else "Who decides on the lunch budget and employer contribution?")
    if f.get("expected"):
        question = ("Would those employees need lunch every working day or only on particular late-shift days?"
                    if e.later else "Which days would those employees need lunch?")
    if path!="stop" and f.get("dinner") and e.later:
        summary.append("night-shift dinner enquiry")
        opportunity="Possible night-shift dinner gap. Delivery feasibility is unverified."
        action="Verify requested time, service nights and feasibility before proposing a pilot."
        question=("Which nights and serving times would work?" if f.get("expected") else
                  "How many night-shift colleagues would normally order dinner?")
    return {"question":None if path=="stop" else question,"summary": " · ".join(summary) or "No confirmed workplace figures or meal arrangements.",
            "focus":path, "opportunity":opportunity, "action":action, "missing":missing}
