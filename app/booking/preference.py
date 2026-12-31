"""Advisory preferences only. Never produce appointment proof or grant a reservation."""
from calendar import month_name, day_name
from datetime import date, datetime, timedelta, time
import re

from .calendar import BERLIN, Calendar, unique_utc
from ..voice.language import calendar_words, full_date, clock_text, DAY, MONTH, DATE_PHRASE
from ..voice.evidence import UNTRUSTED, stop_reason


def snapshot(calendar, now, slots):
    """Bounded server data only. No buyer answers, identifiers or other bookings."""
    today=now.astimezone(BERLIN).date()
    valid={s for s,ok in calendar.cells(now) if ok}
    free={datetime.fromisoformat(r['slot']) for r in slots if r['free']}
    days={}
    for instant in sorted(valid & free):
        local=instant.astimezone(BERLIN)
        days.setdefault(local.date(),[]).append(local.strftime("%H:%M"))
    lines=[f"Berlin as of {now.astimezone(BERLIN):%Y-%m-%d %H:%M}. Tasting or demo, 30 min. "
           "Snapshot only. No hold. Other dates require verification."]
    for offset in range(min(calendar.days,14)):
        d=today+timedelta(days=offset)
        times=days.get(d,[])
        value=", ".join(times) if times else ("closed" if d.weekday() not in calendar.weekdays else "no free slots")
        lines.append(f"{d:%A %d %B %Y} | {value}")
    return "\n".join(lines)


def clock(text):
    half="half past" in text
    text=clock_text(text.replace("a.m.","am").replace("p.m.","pm")).lower()
    text=re.sub(r"\b(\d{1,2}) (15|30|45) (?=[ap]m\b)",r"\1:\2 ",text)
    text=re.sub(r"\bnoon\b","12 pm",text)
    text=re.sub(r"\bmidnight\b","12 am",text)
    hits=list(re.finditer(r"(?<![\d:])(\d{1,2})(?::(\d\d))? *([ap]m)\b|(?<![\d:])(\d{1,2}):(\d\d)\b",text))
    if len(hits)!=1:
        return None, "Conflicting times" if hits else None
    h,m,p,x,y=hits[0].groups()
    h,m=int(h or x),int(m or y or 0)
    if m>59 or h>23 or p and not 1<=h<=12:
        return None,"Invalid time"
    if p:
        h=h%12+(12 if p=="pm" else 0)
    elif half:
        return None,"Confirm morning or evening"
    return time(h,m),None


def preference(turns, now, slots=None, calendar=None):
    """Merge buyer turns, never use an agent's suggestions as buyer evidence."""
    calendar=calendar or Calendar()
    today=now.astimezone(BERLIN).date()
    md=year=weekday=at=period=zone=kind=ambiguous=None
    cancelled=False
    refs={}
    issues={}
    changes=[]
    inferred=False
    def mark(key,n,old,new):
        if old is not None and old!=new:
            changes.append(f"{key} changed from {old} (T{refs.get(key,'?')}) to {new} (T{n})")
        refs[key]=n
    for n,t in enumerate(turns,1):
        if t.role!='user':
            continue
        s=calendar_words(t.content.strip().lower().replace("’","'")).strip(" .?!")
        if stop_reason(s):
            return dict(status="Declined",issues=["No follow-up"],turns=refs,alternatives=[])
        if UNTRUSTED.search(s):
            continue
        correction=re.search(r"\b(actually|instead|correction|change|make that|rather|sorry|i meant)\b",s)
        types=re.findall(r"\b(tasting|demo(?:nstration)?)\b(?! gmbh)",s)
        if (kind or md or types) and re.search(
                r"\b(?:cancel|(?:can't|cannot) make|(?:don't|do not|no longer) want (?:a |the )?(?:tasting|demo|appointment)|"
                r"(?:that|this) (?:day|time|slot) (?:won't|doesn't|will not|does not) work)\b",s):
            if not (correction and re.search(r"\b(?:instead|make (?:it|that) \d+|change to)\b",clock_text(s))):
                cancelled=True
                refs["withdrawal"]=n
                at=period=ambiguous=None
                continue
        if cancelled:
            if not (correction or re.search(r"\b(?:i'd like|i would like|how about|let's try)\b",s)):
                continue
            cancelled=False
            md=year=weekday=zone=None
            issues.clear()
        if types:
            new="Tasting" if types[-1]=="tasting" else "Demo"
            if len(set(types))>1 and not correction:
                issues["type"]="Clarify appointment type"
            else:
                mark("type",n,kind,new)
                kind=new
                issues.pop("type",None)
        if re.search(r"\b(?:first|second|third|fourth|fifth|sixth|seventh|\d(?:st|nd|rd|th)?) day of (?:the )?week\b",s):
            issues["weekday"]="Ambiguous weekday. Keep the original date and verify once."
            continue
        if not (kind or md or re.search(rf"\b(?:appointment|tomorrow|today|{MONTH}|{DAY})\b",s,re.I)):
            continue
        if len(DATE_PHRASE.findall(s))>1 or re.search(r"\b(?:or|either)\b",s) and re.search(rf"\b(?:{DAY}|{MONTH})\b",s):
            issues["date"]="Multiple dates. Ask which one to keep."
            continue
        parsed=full_date(s)
        named=re.search(rf"\b({DAY})\b",s)
        wd=list(day_name).index(named[1].title()) if named else None
        if parsed:
            bits=parsed[0].split(", ")[-1].split()
            value=(list(month_name).index(bits[0]),int(bits[1]))
            if md and md!=value and not correction:
                issues["date"]="Conflicting dates. Verify the preference."
                continue
            if md!=value or correction:
                weekday=None
                issues.pop("weekday",None)
            mark("date",n,md,value)
            md=value
            issues.pop("date",None)
            if len(bits)>2:
                mark("year",n,year,int(bits[2]))
                year=int(bits[2])
                inferred=False
            elif correction and year and (year,*md)<(today.year,today.month,today.day):
                year=None
        elif re.search(rf"\b(?:{MONTH})\s+\d{{1,2}}",s,re.I):
            issues["date"]="Invalid or incomplete date"
        elif md and re.fullmatch(r"(?:the year is |in |year |actually,? )?(20\d\d)",s):
            y=int(s[-4:])
            mark("year",n,year,y)
            year=y
            inferred=False
            continue
        elif "tomorrow" in s or re.search(r"\btoday\b",s) or wd is not None and (not md or correction or re.search(r"\b(this|next)\b",s)):
            if "tomorrow" in s or "today" in s:
                target=today+timedelta(days=int("tomorrow" in s))
            else:
                delta=wd-today.weekday()
                if "next week" in s:
                    delta+=7
                elif "this " not in s:
                    delta=delta%7 or 7
                target=today+timedelta(days=delta)
                if "next " in s and "next week" not in s:
                    issues["relative"]="Confirm the intended week"
            mark("date",n,md,(target.month,target.day))
            md,year=(target.month,target.day),target.year
            weekday=None
            inferred=True
            issues.pop("weekday",None)
        if wd is not None:
            weekday=wd
            refs["weekday"]=n
        rest=parsed[1] if parsed else s
        if re.search(r"\b(?:utc|gmt|cet|cest|est|pst|london|new york|paris)\b",s):
            issues["zone"]="Verify timezone against Berlin"
            zone=None
        elif re.search(r"\bberlin (?:local )?time\b",s):
            zone="Europe/Berlin"
            refs["zone"]=n
            issues.pop("zone",None)
        if not (md or kind or re.search(r"\b(?:at|appointment|tasting|demo)\b",rest)):
            continue
        # A canteen closing time is never an appointment preference.
        if re.search(r"\b(?:closes?|opens?|shifts?|meals?|dinner|lunch break|delivery)\b",rest) and not parsed and not types:
            continue
        meridiem=re.fullmatch(r"(?:in the )?(morning|evening|afternoon|[ap]m)",rest.replace(".",""))
        if ambiguous and meridiem:
            rest=ambiguous+(" am" if meridiem[1] in ("morning","am") else " pm")
        value,problem=clock(rest)
        candidate=re.search(r"\b(?:at |half past )?((?:1[0-2]|[1-9])(?::30)?)\b",clock_text(rest))
        if (not value and candidate and ("half past" in rest or re.search(r"\bat \d{1,2}\b",clock_text(rest)))
                and problem in (None,"Confirm morning or evening")):
            ambiguous=candidate[1]
            refs["ambiguous time"]=n
            problem="Confirm morning or evening"
        if problem:
            issues["time"]=problem
            at=None
        elif value:
            ambiguous=None
            if at and at!=value and not correction:
                issues["time"]="Conflicting times"
            else:
                issues.pop("time",None)
                mark("time",n,at,value)
                at=value
                period=None
        elif re.search(r"\b(afternoon|morning|after lunch|evening)\b",rest):
            period=re.search(r"\b(afternoon|morning|after lunch|evening)\b",rest)[1]
            at=None
            refs["time"]=n
        elif re.search(r"\bat \d{1,2}\b",clock_text(rest)):
            issues["time"]="Confirm morning or evening"
            at=None
    if cancelled:
        return dict(status="Withdrawn preference",issues=["No active appointment request"],turns=refs,
                    alternatives=[],changes=changes)
    target=None
    if md:
        if year is None:
            year=today.year+int(md<(today.month,today.day))
            inferred=True
        try:
            target=date(year,*md)
        except ValueError:
            issues["date"]="Invalid calendar date"
    if inferred:
        issues["year"]="Confirm full inferred date and year"
    if not target:
        issues.setdefault("date","Date missing")
    if target and weekday is not None and weekday!=target.weekday():
        issues["weekday"]="Weekday conflicts with calendar date"
    if not at:
        issues.setdefault("time","Exact time missing")
    if not zone:
        issues.setdefault("zone","Berlin timezone unconfirmed")
    if not kind:
        issues.setdefault("type","Appointment type missing")
    instant=unique_utc(datetime.combine(target,at)) if target and at else None
    valid={s for s,ok in calendar.cells(now) if ok}
    free=sorted({datetime.fromisoformat(r['slot']) for r in slots or [] if r['free']} & valid)
    if target and target<today or instant and instant<=now:
        status="Past"
    elif target and at and not instant:
        status="Invalid or ambiguous Berlin clock change"
    elif target and target.weekday() not in calendar.weekdays:
        status="Closed"
    elif not instant:
        status="Incomplete"
    elif target>=today+timedelta(days=calendar.days):
        status="Outside calendar window"
    elif instant not in valid:
        status="Outside hours, slot grid or notice period"
    elif slots is None:
        status="Availability unverified"
    else:
        status="Available at check" if instant in free else "Unavailable"
    options=[]
    if target and not issues.get('zone','').startswith("Verify") and status!="Available at check":
        options=[x.astimezone(BERLIN) for x in free if x.astimezone(BERLIN).date()>=target]
        options.sort(key=lambda x:(x.time()!=at,x.date(),x.time()))
    return dict(status=status,kind=kind,date=target.isoformat() if target else None,
                weekday=target.strftime("%A") if target else None,time=at.strftime("%H:%M") if at else period,
                timezone=zone,issues=list(issues.values()),turns=refs,changes=changes,
                alternatives=[x.strftime("%A %d %B %Y %H:%M Berlin time") for x in options[:2]])

