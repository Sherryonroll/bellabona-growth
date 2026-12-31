"""Local AI composes a question sequence within a bilingual, evidence-gated grammar."""
import asyncio
import json
import os
import re
from time import perf_counter

import httpx

from ..core import Problem
from .angles import ANGLES
from .language import PLANNER, STRATEGIES, VALUES, OFFICE, choices, render, planner
from ..campaign import PERSONAS
from .portfolio import MISSING
from . import bilingual

MODELS = ("qwen3:4b", "qwen3:8b")
STEPS = ("Introduction", "Discovery", "Closing", "Connection", "Conversation", "Follow-up")
DAYS = (1, 5, 12, 1, 4, 10)
AI = "Local AI · constrained"
FALLBACK = "Deterministic fallback"
HUMAN = "Human edit"


CONSIDERATIONS = {
    "shared": "Individual orders might complement existing team lunches on other days.",
    "remote": "Office attendance may change from one team day to the next.",
    "room": "Colleagues might share a table without choosing the same meal.",
    "print": "Department breaks could differ. Check any current catering first.",
    "plant": "Production and office breaks may fall at different times.",
    "workshop": "Break times might determine when the print team would need meals.",
    "advertising": "Site visits could affect who is back at the office for lunch.",
    "admin": "Ordering and funding may involve different decisions.",
    "staffing": "Only the in-office group might need lunch on a given day.",
    "events": "Office lunches between events may differ from visitor catering.",
    "site": "Confirm whether a shared lunch is relevant at this site.",
}


def strategy(row, persona):
    from .practice import COPY
    if row.get("practice_copy") and persona in COPY:
        topic,first,_,idea,action=COPY[persona]
        return dict(persona=persona,topic=topic.split("|")[1],cta=action.split("|")[1],
                    opportunity=first.split("|")[1],value=idea.split("|")[1],planner=False,
                    hypothesis="Test relevance before assuming a need.",invitation=action.split("|")[1])
    from .site_copy import selected
    scene=selected(row,persona)
    if scene:
        return dict(persona=persona,topic=scene[0].split("|")[0],cta=row["action"],opportunity=row["question"],
                    value=row["angle"],planner=False,hypothesis=row["opportunity"],
                    invitation=scene[4].split("|")[1].format(brand=row["company"],city=row["city"]))
    role = PERSONAS.index(persona)
    kind = row["context"]["kind"]
    topic, *_, cta = STRATEGIES[persona]
    options = choices(row, persona)
    proposed = options[0][0].split("|")[0].format(city=row["city"],brand="Ihr Team")
    value = VALUES[role] if role else OFFICE.get(kind, VALUES[0])
    return dict(persona=persona, topic=topic.split("|")[0], cta=cta.split("|")[0],
                opportunity=proposed, value=value.split("|")[1], planner=planner(kind, role),
                hypothesis=CONSIDERATIONS[kind], invitation=options[2][0].split("|")[1])


def references(row):
    return list(dict.fromkeys(row["site_refs"]+row["context"]["refs"]))


def payload(row, persona, model, version, reverse=False, independent=False):
    """No company text, personal data or raw source content in model prompts."""
    if model not in MODELS:
        raise ValueError
    scene = ANGLES[row["context"]["kind"]]
    options = choices(row, persona)[0]
    pairs = list(zip(("K7", "R2"), (c.split("|")[0] for c in options), strict=True))
    if reverse:
        pairs.reverse()
    task = ("Wählen Sie für Bella&Bona die passendere erste Frage für die Zielrolle. "
            "Nutzen Sie nur den belegten Kontext. Keine Probleme voraussetzen. "
            "Bevorzugen Sie einen konkreten Gesprächseinstieg vor einer Verkaufsfrage. "
            "Der nächste Schritt ist ein praktisches Beispiel. Nur JSON. ")
    if independent:
        task += ("Bewerten Sie jeden Vorschlag unabhängig von der Reihenfolge. Je ein Punkt für "
                 "Bezug zum Beleg, Nutzen für die Rolle, offene Frage ohne Vorannahme und "
                 "passenden Übergang zum Beispiel. Geben Sie je Kennung nur die Summe zurück.")
        props = {key:dict(type="integer", minimum=0, maximum=4) for key,_ in pairs}
    else:
        task += "Geben Sie die Kennung der besten Frage zurück."
        props = {"choice": dict(type="string", enum=[k for k,_ in pairs])}
    from .site_copy import selected
    situation=selected(row,persona)
    brief = dict(role=persona, context=(situation[1] if situation else scene.opening).split("|")[0],
                 next_example=(situation[3] if situation else scene.example).split("|")[0] if persona == PERSONAS[0]
                 else strategy(row,persona)["topic"], options=dict(pairs))
    return dict(model=model, stream=False, think=False, keep_alive="3m",
                options=dict(num_ctx=2048, num_predict=80, temperature=0, seed=version),
                messages=[dict(role="system", content=task),
                          dict(role="user", content=json.dumps(brief, ensure_ascii=False))],
                format=dict(type="object", required=list(props), additionalProperties=False, properties=props))


def parse(answer, data):
    message = answer["message"]
    if (answer.get("done") is not True or answer.get("done_reason") != "stop" or
            message.get("role") != "assistant" or message.get("tool_calls")):
        raise ValueError
    fields = json.loads(message["content"])
    if not isinstance(fields, dict) or set(fields) != set(data["format"]["properties"]):
        raise ValueError
    if "choice" in fields:
        return ("K7", "R2").index(fields["choice"])
    if not all(type(v) is int and 0 <= v <= 4 for v in fields.values()):
        raise ValueError
    return None if fields["K7"] == fields["R2"] else int(fields["K7"] < fields["R2"])


async def compose(client, row, persona, version, only=None, previous=None, manual=False, timeout=40):
    if row["mode"] == MISSING:
        raise Problem(409, "missing", "Verify the workplace before generating.")
    model = os.environ.get("BB_OUTREACH_MODEL", MODELS[0])
    if model not in MODELS:
        raise Problem(503, "configuration", "Check the local outreach model configuration.")
    # A preference for the concrete planning question where the alternative is broad.
    focus = row["context"]["kind"] in {"print", "room", "staffing"} and persona == PERSONAS[0]
    picks = [int(focus), 0, 0, 0, 0, 0]
    start = perf_counter()
    attempts = 0
    reason = ""
    if not manual and only in (None, 0):
        try:
            async with asyncio.timeout(timeout):
                votes = []
                for reverse in (False, True):
                    data = payload(row, persona, model, version, reverse, independent=True)
                    attempts += 1
                    votes.append(parse(await client.request("/api/chat", data), data))
                if votes[0] is not None and votes[0] == votes[1]:
                    picks[0] = votes[0]
                else:
                    reason = "Order disagreement or tie"
        except (TimeoutError, httpx.TimeoutException):
            reason = "Model timeout"
        except httpx.HTTPError:
            reason = "Model unavailable"
        except (TypeError, KeyError, ValueError, AttributeError, RecursionError):
            reason = "Invalid model response"
    ms = round(1000*(perf_counter()-start))
    result = []
    for i, step in enumerate(STEPS):
        old = previous[i] if previous else None
        if only is not None and i != only:
            result.append(old)
            continue
        assisted = i == 0 and attempts and not reason
        note = reason if i == 0 and not manual else ""
        if old and render(row, persona, i, picks)[1] == old["body_de"]:
            picks[i] = 1-picks[i]
            assisted = False
            note = note or "Repeated choice varied"
        origin = AI if assisted else FALLBACK if note else "Reviewed offline template" if manual else "Reviewed template"
        result.append(bilingual.create(row, persona, i, picks, version, old, step=step,
                           channel="Email" if i < 3 else "LinkedIn", day=DAYS[i],
                           origin=origin, reason=note, model=model if i == 0 and attempts else None,
                           evidence=references(row), selection=picks[i],
                           decision=choices(row,persona)[i][picks[i]].split("|")[0]
                           .format(city=row["city"],brand="Ihr Team")))
    return result, dict(requests=attempts, ms=ms, error=reason, model=model if attempts else None)


def quality(row, persona, messages, others=()):
    seen = {bilingual.canonical(m["body"]) for m in others}
    findings = []
    for i, msg in enumerate(messages):
        verdict = bilingual.check(row, persona, i, msg)
        problems = [] if verdict == bilingual.OK else [verdict]
        if msg.get("validation_status") != verdict and not problems:
            problems.append("Validate this translation again.")
        if msg["evidence"] != references(row) or not row["site_refs"]:
            problems.append("Check site and commercial evidence")
        if msg["step"] != STEPS[i] or msg["channel"] != ("Email" if i < 3 else "LinkedIn"):
            problems.append("Wrong sequence step")
        for lang in ("de", "en"):
            text, title = msg.get("body_"+lang, ""), msg.get("subject_"+lang, "")
            if re.search(r"[\[\]{}<>@]|https?://|www\.", (title+text).replace(PLANNER, "")):
                problems.append("Unexpected link, contact or placeholder")
            if PLANNER in text and ("fiktive" if lang=="de" else "fictional") not in text:
                problems.append("Check the demo notice")
            if i == 3 and len(text)>200:
                problems.append(lang.upper()+" connection exceeds 200 characters")
            if text.count("?")>1 or (i == 0 and text.count("?") != 1):
                problems.append("Check the main question")
        key = bilingual.canonical(msg["body"])
        if key in seen:
            problems.append("Duplicate message")
        seen.add(key)
        findings.append(problems)
    return findings
