"""Fixed half-hour cells. Local wall times are never guessed."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import os
import re

from ..core import Problem
from ..voice.evidence import CLOCK, UNTRUSTED, normalized
from ..voice.language import clock_text, full_date, DAY, speech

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
    if text.count("?")>1 or re.search(r"[?!.]\s+(?:do you|would you|are you|is your|what|how|can i|have you)",text):
        return None
    parsed = full_date(text)
    if not parsed:
        return None
    date, rest = parsed
    if not re.search(r" 20\d\d$", date) or re.search(rf"\b(?:{DAY})\b", rest):
        return None
    try:
        local = datetime.strptime(date.split(", ")[-1], "%B %d %Y")
    except ValueError:
        return None
    if ", " in date and date.split(",")[0] != local.strftime("%A"):
        return None
    rest = clock_text(rest)
    clocks = CLOCK.findall(rest)
    if len(clocks) != 1 or re.search(r"\d", CLOCK.sub("", rest)):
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


YES = re.compile(r"(?:yes(?:[, ]+i confirm(?: (?:the |that )?(?:appointment|tasting|demo))?)?|"
                 r"i confirm|yes[, ]+that works|agreed|that works for me)[.!]*")


def proof(turns, evidence, *, live=False):
    if evidence.stopped or evidence.refused or evidence.flagged or evidence.persona_change:
        return None
    # Only the last substantive user turn may confirm. Later changes void prior proof.
    for i in range(len(turns)-1, 0, -1):
        turn = turns[i]
        if turn.role != "user":
            if re.search(r"\d|\b(change|instead|cancel|reschedule|correction)\b", normalized(turn.content)):
                return None
            continue
        if not YES.fullmatch(normalized(turn.content)) or evidence.accepted != i+1:
            return None
        agent = turns[i-1]
        if agent.role != "agent":
            return None
        if live and (agent.end_sec is None or turn.start_sec is None):
            return None
        if agent.end_sec is not None and turn.start_sec is not None and agent.end_sec > turn.start_sec:
            return None
        proposal = readback(agent.content)
        if proposal and i>=2 and turns[i-2].role=="user":
            requested = turns[i-2].content
            stated = readback(requested)
            if stated and stated != proposal:
                return None
            if re.search(r"\b(change|correction|actually|move|instead|make that)\b",normalized(requested)):
                # After a correction, require a complete matching selection before the new readback.
                if not stated:
                    clocks = CLOCK.findall(clock_text(requested))
                    if len(clocks)!=1 or clocks[0] != datetime.fromisoformat(proposal["slot"]).astimezone(BERLIN).strftime("%H:%M"):
                        return None
        if proposal and not (("demo" in turn.content.lower() and proposal["kind"] != "Demo")
                             or ("tasting" in turn.content.lower() and proposal["kind"] != "Tasting")):
            return {**proposal, "readback":i, "agreement":i+1}
        return None
