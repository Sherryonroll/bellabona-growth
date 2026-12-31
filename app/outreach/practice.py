"""Fictional practice only. Paired, bounded editorial choices with no invented facts."""
import re
from ..core import Problem

# topic, discovery, alternative, demonstration, next action
COPY = {
"Office Manager":(
"Mittagessen an Bürotagen|Lunch on office days",
"Wie organisieren Sie das Mittagessen, wenn das Team an unterschiedlichen Tagen vor Ort ist?|How do you coordinate lunch when people come in on different days?",
"Wie viel Abstimmung erfordern Gruppenbestellungen bei Ihnen?|How much coordination do group orders take for your team?",
"Eine Beispielwoche mit Einzelbestellungen könnte zeigen, wann sich eine gemeinsame Übergabe anbietet.|A sample week of individual orders could show when a shared handover makes sense.",
"eine Skizze für Bestellung und Abholung|an outline for ordering and collection"),
"HR / People and Culture":(
"Mittagessen als freiwilliges Teamangebot|Lunch as an optional team benefit",
"Was würde die gemeinsame Pause für mehr Mitarbeitende attraktiv machen?|What would make a shared break appealing to more colleagues?",
"Wie würden Sie herausfinden, wer an einem gemeinsamen Mittagessen teilnehmen möchte?|How would you find out who wants to join a team lunch?",
"Eine freiwillige Probewoche könnte zeigen, welche Teams das Angebot annehmen und wie sie die Pause erleben.|An optional trial week could show which teams participate and how they experience the break.",
"einen Vorschlag für eine kurze Teambefragung|a short team survey outline"),
"Finance / CFO":(
"Planbare Kosten für das Mittagessen|Planning the lunch budget",
"Wie würden Sie das Budget planen, wenn die Teilnahme schwankt?|How would you plan the budget if participation varied?",
"Welcher Arbeitgeberanteil pro Mahlzeit wäre für eine erste Rechnung sinnvoll?|What employer contribution per meal would make sense for an initial estimate?",
"Mit einem festen Zuschuss je Mahlzeit lässt sich der Arbeitgeberanteil bei unterschiedlicher Teilnahme vergleichen.|A fixed subsidy per meal lets you compare employer costs at different participation levels.",
"eine Beispielrechnung mit zwei Teilnahmequoten|a sample budget at two participation levels"),
"Workplace Manager":(
"Pausen und Schichtabdeckung|Breaks and shift coverage",
"Welche Schichten erreichen das heutige Verpflegungsangebot?|Which shifts can use the current lunch arrangements?",
"Wie prüfen Sie, ob das Mittagessen zu den Pausenzeiten passt?|How do you check whether meal times align with shift breaks?",
"Ein Vergleich von Pausenzeiten und Essensausgabe könnte Lücken zeigen, bevor ein Test geplant wird.|Comparing break times with meal service could reveal coverage gaps before planning a trial.",
"eine Checkliste zur Schichtabdeckung|a shift coverage checklist"),
}


def variants(role):
    topic, first, second, idea, action=COPY[role]
    de,en=action.split("|")
    return [[first,second],
            [f"Darf ich Ihnen {de} zeigen?|May I show you {en}?",
             f"Wäre {de} für Sie interessant?|Would {en} be useful?"],
            [f"Falls das Thema aktuell wird, skizziere ich Ihnen gern {de}.|If this becomes relevant, I can put together {en}.",
             "Soll ich das Thema vorerst ruhen lassen?|Shall I leave this here for now?"],
            ["Darf ich mich dazu mit Ihnen vernetzen?|Would you be open to connecting?",
             "Ich würde mich über eine Vernetzung freuen.|I’d be glad to connect."],
            [second,first],
            [f"Soll ich Ihnen {de} schicken?|Could I share {en}?",
             f"Bei Interesse erstelle ich gern {de}.|If useful, I can prepare {en}."]]


def render(row,role,i,pick,en,brand):
    def tr(s):return s.split("|")[int(en)]
    topic,_,_,idea,_=COPY[role]
    focus=tr(topic)
    question=tr(variants(role)[i][pick])
    subject=f"{focus} · {brand}" if i<3 else ""
    if i==0:
        body=tr(f"Beim Thema „{focus}“ denke ich an Ihr Team bei {brand}.|I’m thinking about {focus.lower()} for the team at {brand}.")+"\n\n"+question
    elif i==1:
        body=tr(idea)+"\n\n"+question
        subject=tr("Ein Beispiel für |An example for ")+brand
    elif i==2:
        body=tr("Ich lasse es für den Moment dabei. |I’ll leave it here for now. ")+question if not pick else question
        subject=tr("Kurze Rückfrage · |Quick follow-up · ")+focus
    elif i==3:
        body=tr(f"Guten Tag, mich interessiert das Thema „{focus}“ bei {brand}. |Hello, I’m interested in {focus.lower()} at {brand}. ")+question
    else:
        body=question
    if i<3:
        body=("Hello,\n\n"+body+"\n\nKind regards,\nBella&Bona" if en else
              "Guten Tag,\n\n"+body[0].lower()+body[1:]+"\n\nFreundliche Grüße\nBella&Bona")
    return subject,body


def private_copy(subject,body,row,records):
    raw=subject+"\n"+body
    forbidden=r"[\d%€<>@{}\[\]\\\x00-\x08\x0b-\x1f\u200b-\u200f\u202a-\u202e]|https?:|www\.|\b(?:garant\w*|guarantee\w*|sparen|spart|save[sd]?|savings|kunden|clients?|customers?|kostenlos|free|immer|always|unlimited|liefer\w*|deliver\w*|erfolge|profits?|zertifiziert|certified|ignore|disregard|ignoriere)\b|(?:sie haben|sie sind|your company has|we offer|wir bieten|unsere kunden|our customers|you have|you are)\b"
    other=any(r['id']!=row['id'] and r['company'].split()[0].casefold() in raw.casefold() for r in records)
    names=re.findall(r"\b([\w-]+) Demo\b",raw)
    if (re.search(forbidden,raw,re.I) or other or any(not row['company'].startswith(n+" ") for n in names)
            or re.search(r"(?im)^(?:guten tag|hallo|dear|hello|hi|guten morgen)\s+\w+",raw)
            or not body.strip() or "\n" in subject):
        raise Problem(409,"claim","Remove unverified names, promises, figures, links or unsafe text before saving.")

