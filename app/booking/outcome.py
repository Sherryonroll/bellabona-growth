"""Derive reviewable facts from trusted S6 results, never from browser text."""
import re
from typing import Literal

from ..core import Problem
from ..voice.evidence import identify, normalized, withdrawn, UNTRUSTED, exchange
from ..voice.provider import COMPANY, Turn
from ..voice.review import commercial
from .calendar import BERLIN, appointment_check

Example = Literal["Tasting", "Demo", "Interested", "Declined", "Covered", "Pricing", "Incomplete", "Discovery", "Completed", "Verification"]


def fixture(example: Example, slot,city='Nuremberg'):
    """Scripted role-play, not a call. No audio, permissions or provider credentials."""
    lines = []
    def pair(user, agent):
        lines.extend([Turn(role="user", content=user), Turn(role="agent", content=agent)])
    if example=="Recovery":
        when=slot.astimezone(BERLIN).strftime("%A, %B %d, %Y at %H:%M Berlin time")
        pair("We have around two thirty employees. About ninety are on site.", "How do you handle lunch?")
        pair("We already have a canteen.", "Which shifts does your canteen cover?")
        pair("Our campaign closes at 1 PM. Late shifts miss lunch.", "A complementary option could fill that gap. How many work the late shift?")
        pair("About thirty.", "How many would order a meal?")
        pair("Around twelve.", "Would you like to try a tasting?")
        pair(f"Could we have a tasting on {when}?", f"Please confirm the tasting on {when}.")
        lines.append(Turn(role="user",content="Yeah, yeah, I'd like to try a tasting first."))
        for i,t in enumerate(lines):
            t.start_sec,t.end_sec=i*5.,i*5.+4.
        return lines
    pair(f"We're based in {city}. We have 180 employees. Usually 90 people are on site.",
         "What do people do for lunch?")
    if example == "Completed":
        return lines
    canteen = ("We already have a canteen.", "Which days or shifts does it cover?")
    price = ("That sounds too expensive.", "The range is €7.90 to €10.40 before any extras. Does the employer cover part of that?")
    if example in ("Demo", "Pricing"):
        pair(*price)
    if example == "Pricing":
        return lines
    pair(*canteen)
    if example == "Covered":
        pair("Our canteen covers every shift. We have no gaps.", "Understood. Let's leave it there.")
        return lines
    if example == "Declined":
        pair("No thanks, we are not interested.", "Understood. Goodbye.")
        return lines
    pair("Our canteen closes at 2 PM. Late shifts miss lunch. People bring food from home.",
         "We could explore a meal option just for the late shift.")
    if example == "Discovery":
        return lines
    pair("Correction, we have 175 employees. Actually 75 people are on site.",
         "Thanks for clarifying. Is cost a concern?")
    if example == "Tasting":
        pair(*price)
    pair("Our employer contributes €3 per meal. Our budget is €9 per meal. I approve the lunch budget.",
         "Would you like to explore that further?")
    if example == "Interested":
        pair("I'm interested in learning more.", "Let's check how many people miss lunch first.")
        return lines
    if example == "Verification":
        pair("Could we have a tasting at 11:00 or 14:30?", "Which time and date work best?")
        return lines
    if example == "Incomplete":
        pair("I'd be interested in a tasting.", "Can we revisit dates next time?")
        return lines
    when = slot.astimezone(BERLIN).strftime("%A, %B %d, %Y at %H:%M Berlin time")
    if example == "Tasting":
        pair("I'd be interested in a demo.", f"Can you confirm the demo on {when}?")
    correction = "Correction, " if example=="Tasting" else ""
    pair(f"{correction}I'd like a {example.lower()} on {when}.",
         f"Can you confirm the {example.lower()} on {when}?")
    lines.append(Turn(role="user", content="Yes, I confirm."))
    return lines


def derive(turns, persona, *, live=None):
    if not turns or withdrawn(turns):
        raise Problem(409, "consent", "No usable conversation with consent.")
    e = live.evidence if live else identify(turns)
    c = commercial(e)
    stopped = bool(e.stopped or e.refused)
    validation=appointment_check(turns,e,live=bool(live))
    agreed=validation.pop("proof")
    if live and live.review_flags:
        validation["issues"].extend(live.review_flags)
    extra, refs = {}, {}
    for n, t in enumerate(turns, 1):
        if t.role != "user" or UNTRUSTED.search(normalized(t.content)):
            continue
        for line in re.split(r"(?<!\d)[.!]\s*|[.!](?:\s+|$)", normalized(t.content)):
            for name, prefix in (("budget","our budget is"), ("contribution","our employer contributes")):
                m = re.fullmatch(prefix+r" (?:€\s*)?(\d{1,3}(?:[.,]\d\d)?)( euros?)? per meal", line)
                if m and ("€" in line or m[2]):
                    extra[name], refs[name] = "€"+m[1].replace(",",".")+" per meal", n
            if line in ("i approve the lunch budget","i do not approve the lunch budget"):
                extra["authority"], refs["authority"] = ("Reports authority" if "not" not in line else "No authority"), n
            if line in ("our canteen covers every shift","we have no gaps"):
                extra["covered"], refs["covered"] = True, n
    if e.gap and not e.infrequent:
        c["opportunity"] = ("A late-shift lunch option may cover missed canteen hours. "
                            "Verify how often this happens and how many meals are needed." if e.later else
                            "Additional lunch coverage may help. Check which days and how many people are affected.")
    if e.gap and "expected" in e.facts:
        c["opportunity"] = "Additional coverage could meet estimated demand. Verify which days need service."
    if e.facts.get("dinner") and e.later and not stopped:
        c["opportunity"]="Possible night-shift dinner gap. Delivery feasibility is unverified."
    if extra.get("covered") and not e.gap:
        c.update(opportunity="All shifts covered. No unmet demand identified.", question=None,
                 action="Close the review. No follow-up needed.")
    if e.contribution and not extra.get("contribution") and not stopped and not e.gap:
        c["action"] = "Clarify the employer share and the employee budget."
    if stopped:
        status = "Declined"
        c.update(opportunity="Closed at the prospect’s request.", action=None, question=None)
    elif e.flagged or e.persona_change or (live and live.review_flags) or (extra.get("covered") and e.gap):
        status, agreed = "Verification required", None
    elif agreed or e.date or e.clock or e.accepted:
        status = "Awaiting appointment confirmation"
    elif e.tasting or e.demo:
        status = "Appointment interest"
    elif e.price:
        status = "Pricing concern"
    elif e.interest:
        status = "Interested"
    elif e.gap or (e.canteen and not extra.get("covered")):
        status = "Further discovery required"
    else:
        status = "Conversation completed"
    if not stopped and status in ("Awaiting appointment confirmation","Appointment interest"):
        c["action"] = ("Verify the preferred date, test calendar and night-shift dinner feasibility."
                       if e.facts.get("dinner") and e.later else
                       "Review the evidence and verify the full appointment before booking.")
    if status == "Verification required":
        c["action"] = "Resolve flagged evidence before taking another step."
    if extra.get("budget"):
        c["missing"] = [s for s in c["missing"] if s != "Budget amount"]
    if extra.get("authority"):
        c["missing"] = [s for s in c["missing"] if s != "Decision authority"]
    if extra.get("covered"):
        c["missing"] = [s for s in c["missing"] if s != "Uncovered shifts"]
    for field in ("contribution","budget"):
        if field in e.facts and field not in extra:
            extra[field]=e.facts[field]["value"]
            refs[field]=e.facts[field]["turns"][-1]
    c["missing"].extend(e.clarify)
    if not extra.get("contribution"):
        c["missing"].append("Contribution amount")
    if status in ("Appointment interest","Awaiting appointment confirmation","Verification required") and not agreed:
        c["missing"].append("Verified appointment readback and agreement")
    objections = []
    for title, field in (("Canteen","canteen_objection"), ("Pricing","price")):
        idx = getattr(e, field)
        if field == "canteen_objection" and not idx:
            idx = next((i for i,t in enumerate(turns,1) if t.role=="user" and
                        re.search(r"\bwe already have a canteen\b", normalized(t.content))), None)
        if idx:
            objections.append(dict(title=title, **exchange(turns,idx,title=="Canteen")))
    if e.facts.get("price",{}).get("value")=="sensitive" and not e.price:
        idx=e.facts["price"]["turns"][-1]
        objections.append(dict(title="Price sensitivity", **exchange(turns,idx,False)))
    objections.sort(key=lambda item: item["turn"])
    if agreed:
        for key in ("readback", "agreement"):
            agreed[key+"_text"] = turns[agreed[key]-1].content
    if extra.get("covered") and not e.gap and not stopped:
        c["action"] = None
    return dict(schema="build2.commercial.v1", source_schema="build2.voice.outcome.v2" if live else "synthetic.turns.v1",
                company=COMPANY, persona=persona, simulation=True,
                qualified=False, send_allowed=False, acquisition_kpi_credit=0, origin="live" if live else "synthetic",
                user_turns=[i for i,t in enumerate(turns,1) if t.role=="user" and not UNTRUSTED.search(normalized(t.content))],
                validation=validation, facts=e.facts, evidence=e.model_dump(), extra=extra, references=refs, commercial=c, objections=objections,
                proof=agreed, status=status, stopped=stopped, duration_ms=live.duration_ms if live else None,
                cost_cents=live.cost_cents if live else None, recording=bool(live and live.recording_available),
                turns=[] if live else [t.model_dump(exclude_none=True) for t in turns])


def decision(data, changes, book):
    """A correction changes the reviewed view only. It never rewrites S6 evidence."""
    e = data["evidence"]
    employees = changes.get("employees", e["employees"])
    attendance = changes.get("attendance", e["attendance"])
    if attendance and employees and attendance > employees:
        raise Problem(409,"counts","Check the attendance and employee count.")
    status = data["status"]
    action = data["commercial"]["action"]
    def display(key,value):
        estimated=data.get("facts",{}).get(key,{}).get("approx")
        return ("≈ " if estimated else "")+str(value)
    parts = [display("employees",employees)+" employees" if employees else "Workforce unknown",
             display("attendance",attendance)+" regularly on site" if attendance is not None else "Attendance unknown"]
    edits=changes.get("details",{})
    facts={**data.get("facts",{}),**edits}
    for key in ("late_shift","day_shift","shift_scope","simultaneous","dinner","frequency","current","expected","provider","arrangement","pain","satisfaction","cuisine","meal",
                "switching","menu","price","objection","interest","contribution","employee_share","budget","authority"):
        if key in facts:
            value=facts[key]["value"]
            parts.append(key.replace("_"," ").capitalize()+(" · "+display(key,value) if value is not True else " requested" if key=="menu" else " reported"))
    if e["canteen"] and "arrangement" not in edits:
        parts.append("existing canteen" + (" closing at "+e["closing"] if e["closing"] else ""))
    if e["gap"]:
        parts.append("coverage gap reported")
    if data["extra"].get("covered"):
        parts.append("full coverage reported")
    if e["home"]:
        parts.append("food from home" if facts.get("dinner") else "packed lunches")
    if e["price"] and "price" not in facts:
        parts.append("pricing concern")
    if book:
        proposal = data["proof"]
        status = "Simulated " + proposal["kind"].lower() + " booked"
        action = "Prepare the simulated " + proposal["kind"].lower() + "."
        if e["gap"]:
            action += " Check which days need coverage."
        if e["price"]:
            action += " Review the employee share."
        parts.append(proposal["label"])
    elif data["stopped"] or (data["extra"].get("covered") and not e["gap"]):
        action = None
    if action and "next" in edits:
        action=edits["next"]["value"]
    return status, action, " · ".join(parts + [status])
