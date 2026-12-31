"""Only transport doubles and fictional agents. No Retell account or real media."""
import asyncio
from datetime import datetime
import hashlib
import json
import time
from uuid import uuid4
from unittest.mock import Mock

import httpx
import pytest
from fastapi import FastAPI
from app.campaign import Session
from app.core import Problem
from app.voice import development,history,live,studio
from app.voice.archive import Archive
from app.voice.evidence import stop_reason,withdrawn
from app.voice.provider import HostedRetell,Turn,variables
from app.voice.vault import VoiceError,Credentials
from app.voice.verify import inspect_agent,EMMA_DEVELOPMENT
from app.booking.calendar import Calendar,BERLIN
from tests.test_voice_join import gateway_response
from tests.test_voice import fixture_report
from tools import attended


@pytest.mark.parametrize("line",["End conversation","End the call","I'm done","Hang up",
    "Please don't stop recording","Do not delete my recording","Please end the conversation and keep the recording"])
def test_end_is_not_withdrawal(line):
    assert stop_reason(line)!="withdraw"
    assert not withdrawn([Turn(role="user",content=line)])


@pytest.mark.parametrize("line",["Stop recording","Withdraw my consent","Delete the recording",
    "Don't stop recording. Actually, stop recording.","Don't record me"])
def test_direct_withdrawal(line):
    assert stop_reason(line)=="withdraw"
    assert withdrawn([Turn(role="user",content=line)])
    assert not withdrawn([Turn(role="agent",content=line)])


def test_local_reason_is_idempotent(monkeypatch,tmp_path):
    monkeypatch.setattr("app.voice.archive.dpapi",lambda b,**kw:b)
    a=Archive("fixture","campaign","request",folder=tmp_path)
    a.checkpoint()
    a.discard("history_control")
    ticket=json.loads(a.ticket.read_bytes())
    assert ticket["withdrawn"] and ticket["reason"]=="history_control" and ticket["at"]
    a.discard("spoken_result")
    assert json.loads(a.ticket.read_bytes())==ticket
    with pytest.raises(VoiceError):a.require_consent()


def test_separate_protected_identity(monkeypatch,tmp_path):
    src=Credentials("original","dummy-key","a"*64)
    with pytest.raises(VoiceError):development.credentials(src,src.agent)
    other=development.credentials(src,"fictional_agent")
    assert other.development and other.fingerprint!=src.fingerprint and other.agent!=src.agent
    pin=fixture_report(credential=other.fingerprint,duration_ms=238000)
    monkeypatch.setattr(development,"VAULT",tmp_path)
    monkeypatch.setattr(development,"dpapi",lambda x:x)
    monkeypatch.setattr(development,"unlock",lambda:src)
    path=tmp_path/development.PROFILE
    with pytest.raises(VoiceError):development.profile()
    data=dict(agent=other.agent,source=src.fingerprint,revision=development.REVISION,report=pin.model_dump())
    path.write_text(json.dumps(data))
    assert development.profile()==(other,pin)
    for k in ("agent","source","revision"):
        path.write_text(json.dumps(dict(data,**{k:"changed"})))
        with pytest.raises(VoiceError):development.profile()


@pytest.mark.parametrize("failure",["none","wrong_pin","missing_calendar","changed_prompt","wrong_identity","published"])
def test_attended_mock_with_pinned_calendar(monkeypatch,failure):
    asyncio.run(attended_fixture(monkeypatch,failure))


async def attended_fixture(monkeypatch,failure):
    session=Session(workspace=str(uuid4()))
    creds=Credentials("dev_94","mock-secret","a"*64,True)
    prompt="Approved mock {{persona}} {{company}} {{simulation}} {{berlin_calendar}}"
    monkeypatch.setattr(development,"REVISION",hashlib.sha256(prompt.encode()).hexdigest())
    created=[]
    changed=False
    def reply(request):
        path=request.url.path
        if request.method=="POST":
            assert path=="/v3/create-web-call"
            created.append(json.loads(request.content))
            return httpx.Response(201,json=gateway_response("mock_receipt"))
        assert request.method=="GET"
        if path=="/get-agent/dev_94":
            return httpx.Response(200,json=dict(
                agent_id="dev_94",agent_name="other" if changed and failure=="wrong_identity" else EMMA_DEVELOPMENT,
                version=0,is_published=changed and failure=="published",voice_id="fixture",language="en-US",
                response_engine=dict(type="retell-llm",llm_id="engine",version=0),
                data_storage_setting="everything",data_storage_retention_days=1,timezone="Europe/Berlin",
                contact_memory_config=dict(enable_read=False,enable_update=False),
                guardrail_config=dict(input_topics=["platform_integrity_jailbreaking"],
                    output_topics=["regulated_professional_advice"]+["fixture"]*8),
                opt_in_signed_url=True,max_call_duration_ms=238000))
        if path=="/get-voice/fixture":
            return httpx.Response(200,json=dict(voice_name="Willa",voice_id="fixture",provider="platform"))
        assert path=="/get-retell-llm/engine"
        return httpx.Response(200,json=dict(llm_id="engine",version=0,is_published=False,
            general_prompt="changed" if changed and failure=="changed_prompt" else prompt,
            begin_message="test",general_tools=[dict(type="end_call")],model="tell-1"))
    transport=httpx.MockTransport(reply)
    report=await inspect_agent(creds,transport)
    assert not studio.checks(report)
    monkeypatch.setattr(development,"profile",lambda:(creds,report))
    monkeypatch.setattr(attended.httpx,"AsyncHTTPTransport",lambda **kw:httpx.MockTransport(reply))
    assert (await attended.verify_profile(True)).configuration==report.configuration
    monkeypatch.setattr(live,"operator",lambda:session.workspace)
    monkeypatch.setattr(live.Ledger,"balance",lambda ledger:(458,843113))
    monkeypatch.setattr(live.sys.stdin,"isatty",lambda:True)
    monkeypatch.setattr(live.sys.stdout,"isatty",lambda:True)
    responses=iter(["CONFIRMED","150",live.PHRASE])
    monkeypatch.setattr("builtins.input",lambda _:next(responses))
    monkeypatch.setattr(live,"HostedRetell",lambda c,r:HostedRetell(c,r,transport=transport))
    service=live.prepare(snapshot=lambda:("Stored",report),development=True)
    service.workspace=lambda:session.workspace
    assert service.remaining==150 and service.remaining_ms==843113
    assert service.deadline>time.monotonic() and history.calendar_approved(service)
    booking=Mock()
    booking.store.calendar=Calendar()
    booking.store.slots.return_value=[dict(slot=s.isoformat(),free=ok) for s,ok in
                                    booking.store.calendar.cells(datetime.now(BERLIN))]
    ledger=Mock()
    service.ledger_factory=lambda *a:ledger
    service.archive_factory=lambda *a:Mock()
    if failure=="wrong_pin":service.development_pin="b"*64
    if failure!="missing_calendar":history.attach(FastAPI(),service,booking)
    token=service.review(session,studio.Approval(revision=session.campaign.revision,persona="HR Manager",
                      scenario="lindenwerk-v2",approved=True))["review"]
    consent=studio.Consent(review=token,hosted=True,recording=True,microphone=True)
    changed=True
    if failure!="none":
        with pytest.raises(Problem):await service.start(session,consent)
        ledger.reserve.assert_not_called()
        assert not created
        return
    await service.start(session,consent)
    with pytest.raises(Problem):await service.start(session,consent)
    assert len(created)==1 and created[0]["agent_id"]=="dev_94"
    assert created[0]["agent_override"]["agent"]["max_call_duration_ms"]==238000
    context=created[0]["retell_llm_dynamic_variables"]
    assert {k:v for k,v in context.items() if k!="berlin_calendar"}==variables("HR Manager")
    assert len(context["berlin_calendar"].splitlines())==15
    ledger.reserve.assert_called_once()
    assert ledger.reserve.call_args.args[2]["profile"]=="development94"
    assert "berlin_calendar" not in ledger.reserve.call_args.args[2]["variables"]
    assert service.remaining==50

