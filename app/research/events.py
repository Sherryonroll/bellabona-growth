"""Retain event leads separately from confirmed dated events."""
from datetime import date
import re
from .sources import root
from .discovery import geography

MONTHS="januar februar märz april mai juni juli august september oktober november dezember".split()
EN="january february march april may june july august september october november december".split()
MONTH={m:n+1 for names in (MONTHS,EN) for n,m in enumerate(names)}
DATE=re.compile(r"\b(?:20\d\d-\d\d-\d\d|\d{1,2}\.\d{1,2}\.20\d\d|\d{1,2}\.?\s+(?:"+
                "|".join(MONTH)+r")\s+20\d\d)\b",re.I)
ROLE=r"\boffice[ -]?manager|office management|personalreferent|\bHR (?:business partner|director|manager|specialist|assistant|leader|generalist|referent|coordinator|partner)s?\b|people (?:&|and) culture|personalmanager|talent acquisition|personalsachbearbeit|workplace manage|büroleitung"
OPEN=r"wir suchen|sucht (?:verstärkung|ab|eine)|hiring|jetzt bewerben|apply now|we are recruiting|offene stelle|zum nächstmöglichen zeitpunkt"
MOVE=(r"zieht nach|mietet neue|\bumzug\b|umgezogen|eröffnet|neue.{0,12}büro|\bverlegt|expan(?:sion|diert|ded)|relocat|opening|opened|"
      r"neue arbeitsplätze|zieht (?:.{0,50} )?um\b|mietet Büro|\bbezieht\b|\bbezog\b|\bbezogen\b|"
      r"erweitert|schafft neue Arbeitsplätze|eröffnung|standortwechsel|neue räumlichkeiten|new office")
ORG=r"(?:[A-ZÄÖÜ][\w&.+-]{1,34}\s+){1,4}(?:GmbH(?: & Co\. KG)?|AG|SE|KG|UG)\b"


def stamp(text):
    match=DATE.search(text)
    if not match:
        return None
    t=match[0].lower()
    try:
        if "-" in t:
            return date.fromisoformat(t)
        day,month,year=t.replace("."," ").split()
        return date(int(year),MONTH[month] if month in MONTH else int(month),int(day))
    except (ValueError,KeyError):
        return None


DATELINE=re.compile(r"(?:^|[•\n])\s*[A-ZÄÖÜ][A-ZÄÖÜ /-]{2,45},\s*("+DATE.pattern+r")\s*[–—-]",re.I)


def event_date(text):
    text=DATELINE.sub(" • ",text)
    dates=[]
    for m in DATE.finditer(text):
        before=text[max(0,m.start()-45):m.start()]
        if re.search(r"(?i)(?:publishe[d]|veröffentlicht|meldun[g]|stand|updated|aktualisiert|posted|pressemitteilung|bewerbungsfrist|copyright|anzeige|deadline)(?: am| vom| on| bis)?[ :]*$",before):
            continue
        value=stamp(m[0])
        if value:
            dates.append(value)
    return dates[0] if len(set(dates))==1 else None


def publication(text):
    dateline=DATELINE.search(text)
    if dateline and stamp(dateline[1]):
        return stamp(dateline[1]).isoformat()
    m=re.search(r"(?i)(?:published(?: time)?|veröffentlicht|posted|meldung|pressemitteilung|anzeige)(?: am| vom| on)?[ :]+",text)
    if m:
        dt=stamp(text[m.end():m.end()+30].split("T")[0])
        return dt.isoformat() if dt else None


def clues(row,cfg,metadata=None):
    """No third-party clue is itself a supported company fact."""
    from .evidence import HOSTILE
    text=row["title"]+" • "+row["text"]
    if HOSTILE.search(text):
        return []
    publisher=root(row["url"])
    output=[]
    from .subjects import inspect
    metadata=metadata or inspect(row,cfg)
    sections=re.split(r"(?i)(?=###\s*\d+\. Ergebnis|(?<=\s)\d+\. Ergebnis:)",text)[:10]
    for part in sections:
        job=bool(re.search(ROLE,part,re.I) and re.search(OPEN+r"|stelle|job|arbeitgeber:|gesucht|bewerb|rekrut",part,re.I))
        match=re.search(ROLE if job else MOVE+r"|rückkehr ins büro|return to office|neue benefits|investiert",part,re.I)
        if not match:
            continue
        names=list(dict.fromkeys(re.findall(ORG,part)))
        direct=re.search(r"(?i:Arbeitgeber|employer|Mieter|tenant)\s*:\s*("+ORG+")",part)
        tenant=re.search(r"("+ORG+r")\s+(?:zieht|bezieht|eröffnet|mietet|verlegt|erweitert|schafft|sucht|bezog|hat |opened|relocated|is hiring)",part)
        agency=re.search(r"(?i:Personalvermittlung|Agentur|recruiter):\s*("+ORG+")",part)
        developer=re.search(r"(?i:Projektentwickler|developer):\s*("+ORG+")",part)
        subject=direct or tenant
        hidden=re.search(r"(?i)unseren kunden|für (?:einen|unseren) auftraggeber|our client|undisclosed",part)
        employer=subject[1] if subject else names[0] if len(names)==1 and not (agency or developer or hidden) else None
        if not direct and ((agency and employer==agency[1]) or (developer and employer==developer[1])):
            employer=None
        if hidden and not direct:
            employer=None
        associated=[s["name"] for s in metadata["subjects"] if s["status"]!="Review" and
                    s["relation"] in ("tenant","move","hiring","employer") and s["name"] in part]
        if len(set(associated))==1 and not hidden:
            employer=associated[0]
        elif len(set(associated))>1 or (not direct and employer in
                (metadata.get("owner"),metadata.get("agency"),metadata.get("developer"))):
            employer=None
        if employer and not associated and not direct and not tenant:
            employer=None
        when=event_date(part)
        kind="hiring" if job else "investment" if re.search(r"investiert|rückkehr|return to|benefits|arbeitsplätze",match[0],re.I) else "move"
        age=(date.fromisoformat(row["retrieved"][:10])-when).days if when else None
        status="undated" if age is None else "future" if age<0 else "historical" if age>(cfg.hiring_days if job else cfg.move_days) else "check current status"
        clause=part[max(0,match.start()-65):match.end()+95]
        planned=bool(re.search(r"(?i)\b(?:plant|geplant|vorgesehen|will open|soll|sollen|beabsichtigt)\b",clause))
        lifecycle="Unverified event"
        if employer:
            if status=="historical":
                lifecycle="Historical business event"
            elif planned or status=="future":
                lifecycle="Planned business event"
            elif not when:
                lifecycle="Undated event"
        output.append(dict(lifecycle=lifecycle,confidence="Attributed wording" if employer else "Subject unverified",
           observed=row["retrieved"][:10],owner=metadata.get("owner"),tenant=metadata.get("tenant"),
           publisher=publisher,employer=employer,subject=employer,
           agency=agency[1] if agency else None,developer=developer[1] if developer else None,
           location=geography(part,cfg),kind=kind,event=match[0],date=str(when) if when else None,
           published=row.get("published") or publication(part),retrieved=row["retrieved"],url=row["url"],
           excerpt=part[max(0,match.start()-100):match.end()+265],status=status,
           relative=bool(re.search("gestern|heute|yesterday|vor [0-9]+|days ago",part,re.I))))
    return output
