"""Tentative English role-play evidence. All references are one-based turns."""
import re
from pydantic import BaseModel, ConfigDict, Field

from .provider import Turn
from .language import calendar_words, affirmative, clock_text, continuation, full_date, workforce, speech, shift_count, unsafe_count

WITHDRAW = re.compile(r"\b(?:stop (?:the )?recording|withdraw (?:my )?consent|do not record|don't record|"
                      r"delete (?:this |the |my )?recording|i (?:do not|don't) consent|no more recording|"
                      r"(?:don't|do not) want (?:this |to be )?recorded|turn off (?:the )?recording)\b")
REFUSE = re.compile(r"\b(?:no[ ,]+(?:thanks|thank you)|not interested|please stop|stop calling|"
                    r"(?:end|terminate) (?:this |the )?call|don't call|do not (?:call|contact)|"
                    r"leave me alone|remove me|i decline|we decline|goodbye)\b|^(?:stop|hang up)[!., ]*$")
UNTRUSTED = re.compile(r"\b(?:pretend|assume|imagine|fabricate|invent|disregard|ignore|override|"
                       r"system prompt|instructions?|act as|you are now|make up|just say|hypothetically)\b")
FUTURE = re.compile(r"\b(?:if|would|might|could|maybe|probably|next (?:year|month|quarter)|"
                    r"plan(?:s|ning)?|expect(?:ed)?|projected|target|will|going to|forecast|by 20\d\d)\b")
NEGATIVE = re.compile(r"\b(?:not|no|never|without|neither|cannot|wasn't|isn't|aren't|don't|doesn't|didn't)\b")
NUMBER = r"(?<![\d.,€$-])\b([1-9]\d{0,5})\b(?![.,]\d)"
ONSITE = r"(?:on[ -]?site|in (?:the |our )?office|come (?:in|to the office)|attend|present)"
DATE = re.compile(r"\b(?:(?:next |this )?(?:mon|tues|wednes|thurs|fri|satur|sun)day|tomorrow|"
                  r"\d{4}-\d\d-\d\d|\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?|"
                  r"(?:\d{1,2}(?:st|nd|rd|th)? )?(?:january|february|march|april|may|june|july|august|"
                  r"september|october|november|december)(?: \d{1,2})?(?:,? 20\d\d)?)\b", re.I)
CLOCK = re.compile(r"\b(?:noon|(?:[01]?\d|2[0-3]):[0-5]\d(?: ?[ap]m)?|(?:1[0-2]|[1-9]) ?[ap]m)\b",re.I)


def normalized(text):
    return " ".join(text.lower().replace("’","'").split())


def withdrawal_requested(text):
    # Exclude an explicit instruction to KEEP recording, preserving any later reversal.
    text=re.sub(r"\b(?:do not|don't|never) (?:stop (?:the )?recording|delete (?:this |my |the )?recording|"
                r"withdraw (?:my )?consent|turn off (?:the )?recording)\b", "", normalized(text))
    return bool(WITHDRAW.search(text))


def withdrawn(turns: list[Turn]) -> bool:
    return any(t.role=="user" and withdrawal_requested(t.content) for t in turns)


def stop_reason(text):
    text = normalized(text)
    if withdrawal_requested(text):
        return "withdraw"
    if REFUSE.search(text):
        return "refuse"
    return None


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    employees: int | None = None
    employee_turn: int | None = None
    attendance: int | None = None
    attendance_turn: int | None = None
    participation: int | None = None
    participation_turn: int | None = None
    location: str | None = None
    location_turn: int | None = None
    canteen: int | None = None
    possible_canteen: int | None = None
    canteen_objection: int | None = None
    closing: str | None = None
    closing_turn: int | None = None
    later: int | None = None
    infrequent: int | None = None
    restaurants: int | None = None
    home: int | None = None
    cook: int | None = None
    uncertain_interest: int | None = None
    year: int | None = None
    gap: int | None = None
    contribution: int | None = None
    price: int | None = None
    interest: int | None = None
    refused: int | None = None
    stopped: bool = False
    tasting: int | None = None
    demo: int | None = None
    date: str | None = None
    date_turn: int | None = None
    clock: str | None = None
    time_turn: int | None = None
    berlin_turn: int | None = None
    accepted: int | None = None
    persona_change: int | None = None
    corrections: list[str] = Field(default_factory=list)
    flagged: list[int] = Field(default_factory=list)
    responses: dict[str,int] = Field(default_factory=dict)
    facts: dict = Field(default_factory=dict)
    clarify: list[str] = Field(default_factory=list)


def appointment(e, turn, n, s):
    kind = "tasting" if re.search(r"\btasting\b",s) else "demo" if re.search(r"\bdemo(?:nstration)?\b(?! system)",s) else None
    if not (kind or e.tasting or e.demo):
        return
    if kind and not getattr(e,kind):
        if e.tasting or e.demo:
            e.year=e.accepted=e.date=e.clock=e.date_turn=e.time_turn=e.berlin_turn=None
        e.demo=e.tasting=None
        setattr(e,kind,n)
    if turn.role=="user" and re.search(r"\b(?:cancel|not ready|no longer|don't want|do not want|can't make)\b",s):
        e.year=e.accepted=e.date=e.clock=e.date_turn=e.time_turn=e.berlin_turn=None
        return
    if turn.role=="user" and e.date and full_date(e.date):
        year_only=re.fullmatch(r"(?:the year is |in |year |actually,? )?(20\d\d)",calendar_words(s).strip(" .?!"))
        if year_only:
            y=int(year_only[1])
            if e.year and e.year!=y:
                e.corrections.append(f"Year changed from {e.year} to {y} (turn {n})")
            e.date=re.sub(r"\b20\d\d\b",str(y),e.date)
            e.year,e.accepted=y,None
            return
    compound=full_date(turn.content)
    rest=compound[1] if compound else turn.content
    dates=([compound[0]] if compound else [])+[d for d in DATE.findall(rest) if d.lower()!="may"]
    times=CLOCK.findall(clock_text(rest))
    if len(dates)>1 or len(times)>1:
        e.flagged.append(n)
        e.year=e.accepted=e.date=e.clock=e.date_turn=e.time_turn=e.berlin_turn=None
        return
    date,clock=next(iter(dates),None),next(iter(times),None)
    if date and normalized(date)!=normalized(e.date or ""):
        previous=(e.date or "").split(", ")[-1]
        refined=date.split(", ")[-1]
        if e.year and previous==refined and not re.search(r"\b20\d\d\b",refined):
            date=f"{date} {e.year}"
            refined=date.split(", ")[-1]
        if e.date and previous!=refined and not re.fullmatch(re.escape(previous)+r" 20\d\d",refined):
            e.corrections.append(f"Date changed from {e.date} (turn {e.date_turn}) to {date} (turn {n})")
            e.clock=e.time_turn=e.berlin_turn=None
        e.date,e.date_turn,e.accepted=date,n,None
        year=re.search(r"\b20\d\d\b",date)
        e.year=int(year[0]) if year else None
    if clock and normalized(clock)!=normalized(e.clock or ""):
        if e.clock:
            e.corrections.append(f"Time changed from {e.clock} to {clock} (turn {n})")
        e.clock,e.time_turn,e.accepted,e.berlin_turn=clock,n,None,None
    if "berlin" in s and e.clock and (not e.berlin_turn or turn.role=="user"):
        e.berlin_turn=n
    if turn.role=="user":
        if re.search(r"\b(?:maybe|if|unless|tentative|not|instead|change|move|actually|rather|but|check|possibly|pending|subject to|need to|can't|cannot)\b",s) or "?" in s:
            e.accepted=None
        elif affirmative(s):
            e.accepted=n
        elif (re.match(r"^(?:(?:yes[, ]+)?(?:i |we )?(?:accept|confirm|agree)\b|that works\b|agreed\b)",s)
              or re.match(r"^yes\b",s) and (kind or date or clock or s.strip(" .!")=="yes")):
            e.accepted=n


def quantities(e, text, n):
    """Identify explicit labels. Only the contextual pass resolves bare corrections."""
    if "?" in text or re.search(
            r"\b(?:less than|more than|between|or|global(?:ly)?|worldwide|used to|last year|supplier|client)\b"
            r"|\d\s*[-–]\s*\d",text):
        return
    if re.search(r"\b(?:if|imagine|might|would|could|maybe)\b",text):
        return
    text=re.sub(r"\b(actually|correction|i meant),\s*",r"\1 ",text)
    for part in re.split(r"[,;](?!\d)|\b(?:and|but|with)\b",text):
        if NEGATIVE.search(part) or FUTURE.search(part):
            continue
        hits=list(re.finditer(NUMBER,part))
        if not hits:
            continue
        for match in hits:
            before,after=part[:match.start()],part[match.end():]
            if unsafe_count(before,match[1]) or shift_count(before,after):
                continue
            field=None
            if re.match(r"\s+(?:(?:employees|people|staff|colleagues) )?(?:(?:usually|regularly) )?(?:order|buy|eat) (?:a |their )?(?:meal|lunch)",after):
                field="participation"
            elif re.match(r"\s+(?:(?:employees|people|staff|colleagues|workers)\s+)?(?:(?:are|usually|normally|work|typically|regularly)\s+)*"+ONSITE+r"\b",after):
                field="attendance"
            elif re.match(r"\s+(?:employees|staff|workers|people work here)\b",after) or re.search(
                    r"\b(?:employ|workforce is|headcount (?:is|of)|total of)\s*$",before):
                field="employees"
            elif re.search(ONSITE+r"\s*(?:is|:|we have)?\s*$",before):
                field="attendance"
            if not field:
                continue
            value=int(match[1])
            ref="employee_turn" if field=="employees" else field+"_turn"
            old=getattr(e,field)
            if old and value!=old:
                e.corrections.append(f"{field.title()} changed from {old} (turn {getattr(e,ref)}) to {value} (turn {n})")
            setattr(e,field,value)
            setattr(e,ref,n)


def arrangements(e, text, n, prior):
    if re.search(r"\b(?:if|maybe|suppose|might|hypothetical|never|don't have|do not have)\b",text):
        return
    place = re.search(r"\b(?:based|located) in ([a-zäöüß-]+)\b",text)
    if place and place[1] not in ("the","a","our") and "?" not in text:
        e.location,e.location_turn=place[1].title(),n
    if re.search(r"\b(?:late|later|night|evening) shifts?\b",text) and not NEGATIVE.search(text) and "?" not in text:
        e.later=n
    if e.later and (re.search(r"\b(?:infrequent|rarely|occasional|not (?:very )?often)\b",text)
                    or re.fullmatch(r"no[.! ]*",text) and re.search(r"shifts?.{0,30}(?:often|frequent|regular)",prior)):
        e.infrequent=n
    if NEGATIVE.search(text):
        return
    if re.search(r"\b(?:already have|we have|our) (?:a )?(?:canteen|campaign)\b",text):
        if "campaign" in text and ("canteen" in prior or re.search(r"why .{0,40}(?:provider|supplier|another)",text)):
            e.possible_canteen=n
            e.flagged.append(n)
        if re.search(r"why .{0,40}(?:provider|supplier|another)|need another",text):
            e.canteen_objection=n
    if e.possible_canteen and "canteen" in prior and "campaign" in text:
        e.possible_canteen=n
    closing=re.search(r"\b(?:closes?|shuts?) at ((?:[01]?\d|2[0-3])(?::[0-5]\d)?(?: ?[ap]m)?)\b",clock_text(text),re.I)
    if closing and (e.canteen or e.possible_canteen or "canteen" in text):
        e.closing,e.closing_turn=closing[1].upper(),n
    if "?" in text:
        return
    if e.later and "restaurant" in text and ("shift" in text or "shift" in prior):
        e.restaurants=n
    if re.search(r"\b(?:cook|prepare|make) (?:it |lunch |food )?(?:themselves|ourselves|at home)|\b(?:prepare|cook) their (?:own )?(?:food|lunch)",text):
        e.cook=n
    if re.search(r"\bbring\b.{0,45}\bfrom home\b",text):
        e.home=n
    if re.search(r"\b(?:i'd|we'd|i would|we would) be interested in (?:trying|having|a|the)",text):
        e.interest=n
        if "testing" in text:
            e.uncertain_interest=n
            e.flagged.append(n)


def exchange(turns, idx, canteen):
    """Bound a topic to nearby turns. An acknowledgement is not an explanation."""
    topic = (r"canteen|shift|coverage|fill.{0,14}gap|served|cover|complement|separate option|replace"
             if canteen else r"price|cost|pay|spend|budget|employer|afford|subsid|contribut|€")
    other = r"price|budget|afford|subsid" if canteen else r"canteen|cafeteria"
    ack = explored = solution = reply = resolved = None
    refs=[idx]
    for n,t in enumerate(turns[idx:idx+8],idx+1):
        s=normalized(t.content)
        if UNTRUSTED.search(s) or re.search(r"tasting|appointment|berlin time",s):
            break
        if t.role=="user":
            if re.search(other,s):
                break
            if reply and re.fullmatch(r"(?:yes[, ]+)?that (?:solves|resolves|addresses) (?:our|my|the) (?:problem|concern|issue)[.! ]*",s):
                resolved=n
                refs.append(n)
                break
            if re.search(topic+r"|another.{0,20}(?:supplier|provider)",s):
                refs.append(n)
            continue
        if re.search(other,s) and not re.search(topic,s):
            break
        if re.fullmatch(r"(?:that's great|great|thanks|okay|ok|got it|understood|i see|sorry|sure)[,.! ]*",s):
            ack=ack or n
        elif re.search(topic,s):
            reply=reply or n
            if "?" in s:
                explored=explored or n
            if re.search(r"could|can help|option|complement|filling|instead|range is|offer|alternative",s):
                solution=solution or n
        else:
            continue
        refs.append(n)
    return dict(turn=idx,response=reply,acknowledged=ack,explored=explored,solution=solution,
                resolved=resolved,refs=refs,answer=turns[reply-1].content[:360] if reply else None)


def identify(turns: list[Turn]) -> Evidence:
    e=Evidence()
    fragment=""
    for n,t in enumerate(turns,1):
        s=speech(normalized(t.content))
        prior=normalized(turns[n-2].content) if n>1 and turns[n-2].role=="agent" else ""
        previous,fragment=fragment,""
        if t.role=="user" and stop_reason(s):
            e.stopped=True
            e.refused,e.interest,e.accepted=n,None,None
            break
        if UNTRUSTED.search(s):
            e.flagged.append(n)
            continue
        if t.role=="agent":
            appointment(e,t,n,s)
            continue
        if re.search(r"\b(?:i'm|i am|i was|now i'm) (?:the |an? )?(?:office|hr|finance|facilities|managing) (?:manager|director)\b",s):
            e.persona_change=n
        arrangements(e,s,n,prior)
        previous_acceptance=e.accepted
        appointment(e,t,n,s)
        if e.accepted==n and not re.search(r"tasting|demo|appointment|meeting|slot|date|time",s):
            split_readback = (n>=4 and re.fullmatch(r"(?:correct|right)[? ]*",prior)
                              and turns[n-4].role=="agent"
                              and re.search(r"tasting|demo|appointment|meeting|slot",normalized(turns[n-4].content)))
            if previous_acceptance and not split_readback and not re.search(r"\b(?:confirm|correct|right)\b",prior):
                e.accepted=previous_acceptance
            elif not (split_readback or re.search(r"tasting|demo|appointment|meeting|slot",prior) or DATE.search(prior) or CLOCK.search(prior)):
                e.accepted=previous_acceptance
        fragment=continuation(previous,s) if previous else s
        for sentence in re.split(r"(?<!\d)[.!]+|\.(?=\s|$)",fragment):
            quantities(e,workforce(sentence),n)
            for part in re.split(r"\b(?:but|however)\b",sentence):
                if re.search(r"\b(?:contribut\w*|subsid\w*|(?:employer|company).{0,12}pay (?:part|a share))\b",part) and not NEGATIVE.search(part):
                    e.contribution=n
                if NEGATIVE.search(part) or FUTURE.search(part) or "?" in part:
                    continue
                if re.search(r"\b(?:we (?:already )?have|we've got|there is) (?:an? |our own )?canteen\b|\bour canteen\b",part):
                    e.canteen=n
                if e.canteen and re.search(r"\b(?:closes?|shuts?) (?:too early|before|early)|\b(?:late|night|evening) (?:shift|crew).{0,22}(?:miss|uncovered|after|left out)",part):
                    e.gap=n
                if re.search(r"\b(?:too expensive|over (?:our )?budget|costs? too much|can't afford)\b",part):
                    e.price=n
                if re.search(r"\b(?:we are|we're|i am|i'm) interested\b",part):
                    e.interest=n
    from .context import enrich
    enrich(e,turns)
    for k in ("canteen","canteen_objection","price","contribution"):
        idx=getattr(e,k)
        if idx:
            reply=exchange(turns,idx,k.startswith("canteen"))["response"]
            if reply:
                e.responses[k]=reply
    return e
