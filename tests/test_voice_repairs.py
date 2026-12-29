import asyncio
import json
from typing import get_args
from uuid import uuid4
import httpx
from app.campaign import Session
from app.core import Problem
from app.voice.provider import Persona, Retell
from app.voice.monitor import Transcript
from app.voice.studio import Studio, Approval, Consent
from app.voice.vault import parse
from pathlib import Path
import pytest

from app.voice.evidence import identify, withdrawn
from app.voice.provider import Turn
from app.voice.studio import checks
from tests.test_voice import fixture_report

CASES=json.loads(Path(__file__).with_name("voice_regression.json").read_text(encoding="utf-8"))


def transcript(lines):
    return [Turn(role="agent" if t.startswith("A:") else "user",content=t.removeprefix("A:")) for t in lines]


@pytest.mark.parametrize("name,lines,expected",CASES,ids=[c[0] for c in CASES])
def test_original_cases(name,lines,expected):
    turns=transcript(lines)
    facts=identify(turns)
    actual={k:v for k,v in facts.model_dump(exclude_none=True).items()
            if k in {"employees","attendance","price","canteen","interest","refused","tasting","demo"} or k in expected}
    if withdrawn(turns):
        actual={"withdrawn":True}
    assert actual==expected
    if name=="Closing":
        assert facts.gap==1
    if name=="Contribution":
        assert facts.contribution==1
    if name=="Persona":
        assert facts.persona_change==1
    if name=="Reschedule":
        assert facts.date=="Thursday" and facts.clock=="noon" and not facts.accepted
    if name=="Acceptance":
        assert facts.accepted==1 and facts.tasting==1


@pytest.mark.parametrize("ms",[1,180000,238000,240000])
def test_safe_duration(ms):
    assert not checks(fixture_report(duration_ms=ms))


@pytest.mark.parametrize("ms",[-1,0,240001,None])
def test_duration_invalid(ms):
    assert checks(fixture_report(duration_ms=ms))


def test_stale_acceptance():
    e=identify(transcript(["A:Would a tasting on Wednesday at 10:30 Berlin time work?",
                           "Yes, I accept.","Change that to Friday at 11:00 Berlin time."]))
    assert e.date=="Friday" and e.clock=="11:00" and not e.accepted and e.tasting
    assert identify(transcript(["Maybe a tasting next Friday."])).accepted is None


def test_refusal_precedes_future_turns():
    e=identify(transcript(["No, thank you.","We are interested in a tasting.","We have 80 employees."]))
    assert e.refused==1 and not e.interest and not e.employees and not e.tasting


def test_caption_stop_is_sticky_and_withdrawal_wins():
    relay=Transcript()
    creds=parse(b"agent_mock\nsynthetic-only-key","f"*64)
    def event(text):
        relay.apply(dict(type="transcript_updated",transcripts=[
            dict(role="user",id="user_0",content=text,time_sec=1)]),creds)
    event("No thanks.")
    event("Actually we are interested")
    assert relay.stop=="refuse"
    event("Stop recording")
    event("No thanks")
    assert relay.stop=="withdraw"


@pytest.mark.parametrize("role",get_args(Persona))
def test_approved_dynamic_contract(role):
    report=fixture_report(duration_ms=238000)
    session=Session(workspace=str(uuid4()))
    studio=Studio(lambda:session.workspace,lambda:("Stored",report))
    sent=[]
    def mock(request):
        sent.append(json.loads(request.content))
        return httpx.Response(503)
    studio.adapter=Retell(parse(b"agent_mock\nsynthetic-only-key",report.credential),httpx.MockTransport(mock))
    studio.reviewed,studio.remaining=report.configuration,600
    def approve(persona):
        return studio.review(session,Approval(scenario="lindenwerk-v2",revision=session.campaign.revision,persona=persona,approved=True))
    old=approve("HR Manager" if role!="HR Manager" else "Office Manager")
    new=approve(role)
    expected=dict(persona=role,company="Lindenwerk Demo GmbH",simulation="true")
    assert new["variables"]==expected
    for approval in [old,new]:
        with pytest.raises(Problem):
            asyncio.run(studio.start(session,Consent(review=approval["review"],recording=True,hosted=True,microphone=True)))
        if approval==old:
            assert not sent
    assert len(sent)==1 and sent[0]["retell_llm_dynamic_variables"]==expected
    assert sent[0]["agent_override"]["agent"]["max_call_duration_ms"]==238000


@pytest.mark.parametrize("change",[dict(extra_charges=True),dict(scenario_inputs=False),dict(output_guards=8)])
def test_unpriced_or_incomplete_scenario_blocks_launch(change):
    assert checks(fixture_report(**change))


def test_agent_questions_do_not_confirm_user_facts():
    e=identify(transcript(["A:Do you have 150 employees and an existing canteen?","I'm not sure."]))
    assert not e.employees and not e.canteen


def test_more_conservative_language():
    assert not identify(transcript(["We plan to add 30 employees."])).employees
    assert identify(transcript(["We have 90 employees.","Actually, 60, not 90."])).employees==60
    assert not identify(transcript(["A:How about a tasting on Friday?","Yes, but I need to check."])).accepted
    assert not identify(transcript(["A:Would you like a tasting?","Yes, we have 61 employees."])).accepted
    assert identify(transcript(["We have 50 employees and will hire 20 employees next year."])).employees==50
    assert identify(transcript(["We have 91 employees and 27 on site.","Actually 82 employees, not 91."])).employees==82
