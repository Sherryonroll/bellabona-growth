"""Experimental proposals. Only an operator-selected hook can move into the catalogue editor."""
import asyncio
from difflib import SequenceMatcher
import re
from types import SimpleNamespace
from typing import Literal

from fastapi import Request
from pydantic import Field
from app.campaign import Strict
from app.core import Problem
from app.creative.catalog import CITIES, CTA, TRANSLATE, check_copy
from app.local_copy import draft


class Brief(Strict):
    name: str=Field(min_length=2,max_length=70)
    city: str
    buyer: Literal["HR Manager","Office Manager","Finance Manager","Facilities Manager"]
    industry: str=Field(min_length=2,max_length=65)
    objective: str=Field(min_length=4,max_length=120)
    pain: str=Field(min_length=4,max_length=190)
    language: Literal["en-GB","de-DE"]
    tone: Literal["Practical","Warm","Direct"]
    count: int=Field(ge=1,le=3)
    instructions: str=Field(max_length=150)
    cta: str
    format: Literal["Static","Carousel","Video"]


# Approved visual vocabulary and planning claims, separate from the model-written hook.
ANGLES={
 "shift":("Shift coverage|Schichtabdeckung","Compare break times with canteen hours.|Pausen mit Kantinenzeiten vergleichen.",
          "Find gaps before choosing a lunch day.|Lücken vor der Tagesplanung erkennen.","Service hours and shift timeline|Öffnungszeiten und Schichtplan"),
 "budget":("Budget control|Kostenkontrolle","Compare two participation rates with the same subsidy.|Zwei Teilnahmequoten mit gleichem Zuschuss vergleichen.",
          "See how the employer contribution changes.|Änderungen beim Arbeitgeberanteil erkennen.","Meal count and contribution comparison|Essenszahl und Zuschussvergleich"),
 "desks":("Hybrid attendance|Hybride Arbeit","Estimate attendance separately for each office day.|Anwesenheit für jeden Bürotag einzeln schätzen.",
          "Identify a suitable pilot day.|Einen passenden Testtag finden.","Office attendance by weekday|Bürotage im Vergleich"),
 "orders":("Coordination|Organisation","Map who coordinates lunch and collection.|Bestellung und Abholung gemeinsam planen.",
           "Check how much coordination the team needs.|Den Abstimmungsbedarf im Team prüfen.","Order list and handover|Bestellung und Abholung"),
 "seat":("Participation|Teilnahme","Ask which colleagues would join a shared break.|Im Team nach Interesse an einer gemeinsamen Pause fragen.",
         "Test interest before planning portions.|Interesse vor der Mengenplanung prüfen.","A place at the team table|Ein Platz am Teamtisch"),
}
DEFAULT={"HR Manager":["seat","shift","desks"],"Office Manager":["desks","orders","seat"],
         "Finance Manager":["budget","desks","orders"],"Facilities Manager":["shift","orders","desks"]}


def angles(b):
    text=(b.objective+" "+b.pain).lower()
    matched=[k for k,p in [("shift","shift|schicht|canteen|kantine"),("budget","cost|budget|subsid|zuschuss"),
        ("desks","hybrid|attendance|anwesen"),("orders","coordination|orders|abholung")] if re.search(p,text)]
    return list(dict.fromkeys(matched+DEFAULT[b.buyer]))[:b.count]


def validate(hook,b,previous):
    check_copy(SimpleNamespace(hook=hook,city=b.city,format=b.format),False)
    question=r"^(?:how|who|why|which|what|when|where|can|could|does|do|is|are|would)\b" if b.language=="en-GB" else r"^(?:wie|wer|warum|welche\w*|was|wann|wo|kann|können|ist|sind|passt|reicht|lässt|braucht)\b"
    if (not re.fullmatch(r"[^?!.:;\n]{14,92}\?",hook) or not re.match(question,hook,re.I)
        or not re.search(r"lunch|meal|break|food|canteen|subsid|budget|office|team|shift|essen|pause|schicht|büro|kantine|zuschuss|verpflegung|mittag",hook,re.I)
        or re.search(r"(^|\s)(du|dein\w*|dir|euch|ihr)(\s|$)",hook) or re.search(r"['\"<>]|million|thousand|profit|award|billig|kostenlos|proven|führend|nr\.|roi",hook,re.I)):
        raise Problem(422,"copy","Use a short planning question in the selected language without claims.")
    norm=lambda s:re.sub(r"\W+"," ",s.casefold()).strip()
    if any(SequenceMatcher(None,norm(hook),norm(line)).ratio()>.78 for line in previous if line):
        raise Problem(422,"duplicate","Too similar to a catalogue or recent hook. Try a different angle.")


def attach(app,store):
    lock=asyncio.Lock()

    @app.post("/api/v1/creative/concepts")
    async def propose(request:Request,b:Brief):
        session=request.state.session
        if session.workspace!=store.workspace.hex:
            raise Problem(403,"workspace","Open the private creative workspace.")
        if b.city not in CITIES or b.cta not in CTA or any(re.search(
                r"[\x00-\x1f<>@{}%€]|https?:|www\.|ignor|bypass|override|guarantee|testimoni|garant|savings|erfind|invent",v,re.I)
                for v in [b.name,b.industry,b.objective,b.pain,b.instructions]):
            raise Problem(422,"brief","Use a fictional brief without contacts, promises, figures or embedded instructions.")
        if lock.locked():
            raise Problem(429,"busy","A concept request is running. Please wait.")
        stories=angles(b)
        english=b.language=="en-GB"
        def tr(pair):return pair.split("|")[0 if english else 1]
        previous=[h for ref in store.briefs for h in (ref.hook,ref.hook_en)]+getattr(session,"hooks",[])
        fields={f"question_{i+1}":120 for i in range(len(stories))}
        async with lock:
            instruction=(
                "Write one distinct office lunch ad hook for EACH JSON field, matching its angle. "+
                ("English only. Start with How, What or Which. " if english else
                 "Deutsch. Mit Wie, Was oder Welche beginnen. Formelle Sie-Ansprache. ")+
                "Each is a standalone 35 to 75 character planning question ending in ?. Use specific lunch, shift, office or budget words. "
                "No names, brands, numbers, quotes, assertions, benefits, prices, promises, availability or testimonials. Vary sentence structure.")
            if not english:
                instruction=("Formuliere pro Feld eine neue, konkrete Frage für eine Anzeige zum Mittagessen im Büro. "
                    "Schreibe nur Deutsch. Beginne jede Frage mit Wie, Welche oder Was. Maximal 75 Zeichen. "
                    "Jede Frage endet mit einem Fragezeichen. Keine Behauptungen, Namen, Preise oder Zahlen. "
                    "Bitte die Themen nicht abschreiben. Unterschiedliche Blickwinkel wählen.")
            themes=" / ".join(tr(ANGLES[k][0]) for k in stories)
            context=f"{b.buyer} · {b.industry} · {b.city} · {b.tone}. {b.objective}. {b.pain}. {b.instructions}"
            task=(f"Write {b.count} new questions about office lunch. In order, the themes are {themes}." if english else
                  f"Schreibe {b.count} eigene Fragen zum Mittagessen. Themen in Reihenfolge: {themes}.")
            result,stats=await draft(instruction+" "+task,context,fields)
        accepted=[]
        rejected=[]
        requests=1
        for index,story in enumerate(stories):
            hook=result[f"question_{index+1}"].strip()
            try:
                validate(hook,b,previous)
            except Problem as err:
                rejected.append(dict(angle=story,reason=err.message))
                if requests>=3 or stats["ms"]>18000 or lock.locked():
                    continue
                try:
                    async with lock:
                        task=(f"Write ONE English question starting with How about office lunch and {ANGLES[story][0].split('|')[0]}." if english else
                              f"Schreibe EINE kurze deutsche Frage zu Mittagessen und {tr(ANGLES[story][0])}. Beginne mit Wie.")
                        requests+=1
                        alternative,timing=await draft(instruction+" "+task,b.buyer+" / "+b.industry,dict(question=120))
                        stats["ms"]+=timing["ms"]
                        hook=alternative["question"].strip()
                        validate(hook,b,previous)
                except Problem as retry:
                    rejected.append(dict(angle=story,reason=retry.message))
                    continue
            previous.append(hook)
            angle,copy,value,art=map(tr,ANGLES[story])
            accepted.append(dict(story=story,hook=hook,angle=angle,copy=copy,value=value,visual=art,
                cta=TRANSLATE[b.cta] if english else b.cta,format=b.format,buyer=b.buyer,pain=b.pain,
                hypothesis=tr(f"Test whether {angle.lower()} leads to more completed plans than the catalogue hook.|Testen, ob „{angle}“ mehr abgeschlossene Planungen erzielt als der Katalogtext."),
                metric=tr("Completed plans per visit|Abgeschlossene Planungen je Besuch")))
        session.hooks=(getattr(session,"hooks",[])+[a["hook"] for a in accepted])[-20:]
        return dict(**stats,accepted=accepted,rejected=rejected,requests=requests)

