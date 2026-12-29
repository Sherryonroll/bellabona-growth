"""Fixed half-hour cells. Local wall times are never guessed."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import os
import re

from ..core import Problem
from ..voice.evidence import CLOCK, UNTRUSTED, normalized
from ..voice.language import clock_text, full_date, DAY, MONTH, speech, affirmative

BERLIN = ZoneInfo("Europe/Berlin")
UTC = timezone.utc
CELL = timedelta(minutes=30)


@dataclass(frozen=True)
class Calendar:
    weekdays: tuple = (0, 1, 2, 3, 4)
    start: int = 9
    end: int = 17
    days: int = 14

    @classmethod
    def configured(cls):
        days = tuple(int(d)-1 for d in os.getenv("BB_BOOKING_DAYS", "1,2,3,4,5").split(","))
        start, end = map(int, os.getenv("BB_BOOKING_HOURS", "9-17").split("-"))
        if not days or not set(days) <= set(range(7)) or not 0 <= start < end <= 24:
            raise ValueError("Check booking weekdays and hours.")
        return cls(days, start, end)

    def cells(self, now):
        today = now.astimezone(BERLIN).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
        for day in range(self.days):
            date = today + timedelta(days=day)
            if date.weekday() in self.weekdays:
                for i in range(self.start*2, self.end*2):
                    local = date + CELL*i
                    instant = unique_utc(local)
                    if instant and unique_utc(local+CELL) == instant+CELL:
                        yield instant, instant >= now+timedelta(hours=2)

    def check(self, slot, now):
        if not dict(self.cells(now)).get(slot):
            raise Problem(409, "unavailable", "Outside current availability. Check another time.")


def unique_utc(local):
    options = {local.replace(tzinfo=BERLIN, fold=f).astimezone(UTC) for f in (0, 1)}
    if len(options) == 1:
        instant = options.pop()
        if instant.astimezone(BERLIN).replace(tzinfo=None) == local:
            return instant


def label(slot):
    return slot.astimezone(BERLIN).strftime("%A, %d %B %Y at %H:%M Berlin time")


def readback(text):
    """One exact appointment in one agent turn. Fail closed on alternatives."""
    text = speech(normalized(text))
    kinds = re.findall(r"\b(tasting|demo(?:nstration)?)\b", text)
    if (len(kinds) != 1 or not re.search(r"\bberlin (?:local )?time\b", text)
            or UNTRUSTED.search(text) or re.search(
                r"\b(if|instead|either|or|maybe|not|unless|tentative|tomorrow|today|next|utc|gmt|cet|cest|cancel)\b", text)):
        return None
    if not re.search(r"\b(?:confirm|correct|right|does that work|is that|shall we|please verify|read back)\b",text):
        return None
    if re.search(r"\b(?:half past|o'clock)\b",text) and not re.search(r"\b(?:[ap]\.?m|morning|evening|afternoon)\b",text):
        return None
    if re.search(r"\b(?:and (?:can|will|do|does|are|what|who|would|is)|how about|who|where|why|which|your name|email)\b",text):
        return None
    if text.count("?")>1 or re.search(r"[?!.]\s+(?:do you|would you|are you|is your|what|how|can i|have you)",text):
        return None
    if re.search(r"\b(?:budget|lunch preferences|how many|subsidy|price|unless|pending|possibly|can't|don't|never|won't|before|after|around|roughly)\b",text):
        return None
    parsed = full_date(text)
    if not parsed:
        return None
    date, rest = parsed
    if ", " not in date or not re.search(r" 20\d\d$", date) or re.search(rf"\b(?:{DAY}|{MONTH})\b", rest, re.I):
        return None
    try:
        local = datetime.strptime(date.split(", ")[-1], "%B %d %Y")
    except ValueError:
        return None
    if ", " in date and date.split(",")[0] != local.strftime("%A"):
        return None
    rest = clock_text(rest)
    clocks = CLOCK.findall(rest)
    if len(clocks) != 1 or re.search(r"\d|\b(?:[ap]m|morning|evening|afternoon)\b", CLOCK.sub("", rest),re.I):
        return None
    token = clocks[0].upper().replace(" ", "")
    if token == "NOON":
        token = "12:00"
    fmt = ("%I:%M%p" if ":" in token else "%I%p") if token.endswith("M") else "%H:%M"
    try:
        time = datetime.strptime(token, fmt)
    except ValueError:
        return None
    slot = unique_utc(local.replace(hour=time.hour, minute=time.minute))
    if slot:
        return dict(kind="Tasting" if kinds[0] == "tasting" else "Demo",
                    slot=slot.isoformat(), label=label(slot))


CLOSING = re.compile(r"(?:thanks(?: a lot)?|thank you(?: very much)?|great thanks|have a (?:good|nice) day|bye)[.! ]*")


def appointment_check(turns, evidence, *, live=False):
    """Report each gate, even when another gate already prohibits a reservation."""
    last=next((i for i in reversed(range(len(turns))) if turns[i].role=="user"
               and not CLOSING.fullmatch(normalized(turns[i].content))),None)
    candidates=[j for j,t in enumerate(turns) if t.role=="agent" and
                re.search(r"\b(?:tasting|demo(?:nstration)?)\b(?! system)",normalized(t.content))
                and re.search(r"berlin|confirm|time|\d|day\b|o'clock",normalized(t.content))]
    idx=last-1 if last and last-1 in candidates else (candidates[-1] if candidates else None)
    agent=turns[idx] if idx is not None else None
    text=speech(normalized(agent.content)) if agent else ""
    date=full_date(text)
    clocks=CLOCK.findall(clock_text(date[1] if date else text))
    kinds=re.findall(r"\b(tasting|demo(?:nstration)?)\b",text)
    kind=("Tasting" if kinds[0]=="tasting" else "Demo") if len(kinds)==1 else None
    adjacent=bool(last and idx==last-1)
    reply=normalized(turns[last].content) if last is not None else ""
    assent=adjacent and affirmative(reply) and evidence.accepted==last+1
    proposal=readback(text)
    checks={
        "Appointment type":kind,
        "Date":date[0] if date else None,
        "Year":date[0][-4:] if date and re.search(r" 20\d\d$",date[0]) else None,
        "Time":clocks[0].upper() if len(clocks)==1 else None,
        "Timezone":"Berlin" if re.search(r"\bberlin (?:local )?time\b",text) else None,
        "Full readback":proposal["label"] if proposal else None,
        "Verbal assent":f"Turn {last+1}" if assent else None,
    }
    issues=[]
    if not proposal:
        issues.append("Ask for one complete, unambiguous readback with a matching weekday, year and Berlin time.")
    if not assent:
        issues.append("A clear answer immediately after the final readback is required.")
    if kind and (("demo" in reply and kind!="Demo") or ("tasting" in reply and kind!="Tasting")):
        issues.append("The reply names a different appointment type.")
    if evidence.stopped or evidence.refused or evidence.persona_change:
        issues.append("Refusal or changed role prevents booking.")
    for ref in evidence.flagged:
        if ref==evidence.possible_canteen:
            issues.append(f"Commercial review pending. Verify canteen wording on turn {ref}.")
        else:
            issues.append(f"Unresolved evidence on turn {ref}.")
    if adjacent:
        if idx and agent.start_sec is not None and turns[idx-1].end_sec is not None and turns[idx-1].end_sec>agent.start_sec:
            issues.append("The start of the readback overlapped earlier speech.")
        start,end=turns[last].start_sec,agent.end_sec
        if start is None or end is None:
            if live:
                issues.append("Missing speaker timing.")
        elif start<end:
            issues.append("The reply interrupted the readback.")
        if live:
            reply_end=turns[last].end_sec
            if (agent.start_sec is None or end is None or agent.start_sec>=end or start is None
                    or reply_end is None or start>=reply_end or idx and turns[idx-1].end_sec is None):
                issues.append("Verify full speaker timing for the appointment exchange.")
            elif last+1<len(turns) and (turns[last+1].start_sec is None or turns[last+1].start_sec<reply_end):
                issues.append("The next turn overlaps the answer or lacks timing.")
        if idx and turns[idx-1].role=="user":
            requested=normalized(turns[idx-1].content)
            prior=readback(requested)
            change=re.search(r"\b(change|correction|actually|move|instead|make that|reschedule)\b",requested)
            requested_types=re.findall(r"\b(?:demo(?:nstration)?|tasting)\b",requested)
            if requested_types and (len(requested_types)>1 or (requested_types[0]=="tasting")!=(kind=="Tasting")):
                issues.append("Verify the latest requested appointment type.")
            if prior and proposal and prior!=proposal:
                issues.append("The readback differs from the requested appointment.")
            elif proposal and not prior:
                parsed=full_date(requested)
                given=CLOCK.findall(clock_text(parsed[1] if parsed else requested))
                local=datetime.fromisoformat(proposal["slot"]).astimezone(BERLIN)
                mismatched=parsed and parsed[0] not in (date[0],date[0].split(", ")[-1])
                weekday=re.search(rf"\b{DAY}\b",requested)
                if (mismatched or weekday and weekday[0].title()!=local.strftime("%A")
                        or change and not (parsed or given or requested_types)
                        or re.search(r"\b(?:cancel|don't|do not|unless|if|maybe|either|or)\b",requested)
                        or not given and re.search(r"\b(?:o'clock|half past|at \d+)\b",clock_text(requested))):
                    issues.append("Repeat the complete corrected selection.")
                elif given:
                    token=given[0].upper().replace(" ","")
                    variants={local.strftime(f) for f in ("%H:%M","%I:%M%p","%I%p") if f!="%I%p" or not local.minute}
                    if len(given)!=1 or token.lstrip("0") not in {v.lstrip("0") for v in variants}:
                        issues.append("Check the requested time against the readback.")
        for t in turns[last+1:]:
            closing=normalized(t.content)
            if t.role=="agent" and (re.search(r"\d|\b(change|instead|cancel|reschedule|correction|tomorrow|noon|o'clock|half past)\b|\?",closing)
                    or re.search(r"\btasting\b" if kind=="Demo" else r"\bdemo(?:nstration)?\b(?! system)",closing)):
                issues.append("The conversation continued with a possible change.")
                break
    valid=None if issues else {**proposal,"readback":idx+1,"agreement":last+1}
    return dict(checks=checks,issues=issues,proof=valid)


def proof(turns, evidence, *, live=False):
    return appointment_check(turns,evidence,live=live)["proof"]
