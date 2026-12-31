"""Fictional private receipts. No provider, network or real credential."""
import asyncio
from datetime import datetime,timezone
import json
from pathlib import Path
from unittest.mock import AsyncMock,Mock
from uuid import uuid4

import httpx
import pytest

from app.voice import archive,history
from app.voice.provider import Result,Turn,variables,SCENARIO
from app.voice.studio import operator_cue
from app.voice.vault import VoiceError
from app.core import Problem
from app.booking.preference import snapshot
from app.booking.calendar import Calendar
from tests.voice_fixture import Mock as Synthetic

NOW=datetime(2026,12,30,12,tzinfo=timezone.utc)


@pytest.fixture
def case(tmp_path,monkeypatch):
    # Cryptographic storage tested independently by the attended restart suite.
    monkeypatch.setattr(archive,"dpapi",lambda b,**kwargs:b)
    key=uuid4()
    scope=(str(uuid4()),str(uuid4()))
    a=archive.Archive(*scope,key.hex,folder=tmp_path)
    a.checkpoint()
    m=Synthetic()
    studio=m.studio
    studio.results_access=True
    p="HR Manager"
    row=dict(request=key,created=NOW,call_id=m.call,cents=None,duration_ms=None,
        context=dict(origin="live",scenario=SCENARIO,simulation=True,persona=p,approved=True,
            configuration=m.report.configuration,credential=m.report.credential,
            version=m.report.version,variables=variables(p),reserved_ms=238000,reserved_cents=100,
            consent=dict(microphone=True,hosted=True,recording=True)))
    provider=Mock(result=AsyncMock(),download=AsyncMock(return_value=b"fixture"),transport=AsyncMock())
    monkeypatch.setattr(history,"HostedRetell",lambda c,r:provider)
    monkeypatch.setattr(history,"unlock",lambda:m.creds)
    ledger,store=Mock(),Mock()
    def settle(k,call,c,d):
        assert k==key.hex and call==m.call
        assert row["cents"] in (None,c) and row["duration_ms"] in (None,d)
        row.update(cents=c,duration_ms=d)
    ledger.settle.side_effect=settle
    def check(local=False):
        asyncio.run(history.retrieve(studio,a,ledger,row,local,store,scope))
    result=Result(turns=[Turn(role="agent",content="What would you like?"),
                         Turn(role="user",content="I would like a tasting.")],
        recording=None,successful=False,end_reason="user_hangup",duration_ms=8500,cents=1.234567)
    provider.result.return_value=result
    return a,row,check,provider,ledger,store,studio,result


def test_receipt_delayed_then_complete(case):
    a,row,check,provider,ledger,store,studio,result=case
    view=lambda:history.describe(row,a,None,None)
    assert view()["state"]=="Interrupted"
    assert history.describe(row,a,None,"Connecting")["state"]=="Connecting"
    provider.result.return_value=result.model_copy(update=dict(cents=None,turns=[]))
    with pytest.raises(VoiceError,match="cost_pending"):
        check()
    assert view()["state"]=="Processing" and not view()["can_read"]
    ledger.settle.assert_not_called()
    provider.result.return_value=result.model_copy(update=dict(turns=result.turns[:1]))
    check()
    assert view()["can_fetch"] and not view()["can_read"]
    provider.result.return_value=result
    check()
    assert view()["decision"]=="Awaiting review" and view()["can_read"] and not view()["audio"]
    assert view()["successful"] is False and view()["cost"]=="0.01234567" and row["cents"]==2
    original=a.notes.read_bytes()
    provider.result.return_value=result.model_copy(update=dict(recording="private-temporary-link"))
    check()
    assert a.read_audio()==b"fixture" and not view()["can_fetch"]
    assert original==a.notes.read_bytes()
    check()
    provider.download.assert_awaited_once()
    provider.create.assert_not_called()
    ledger.reserve.assert_not_called()
    assert view()["audio"] and not a.pending.exists()
    assert provider.receipt==row["request"].hex
    with pytest.raises(VoiceError):
        history.verified(a,dict(row,request=uuid4()))
    with pytest.raises(VoiceError):
        history.verified(a,dict(row,call_id="other"))
    provider.result.return_value=result.model_copy(update=dict(turns=result.turns[::-1]))
    with pytest.raises(VoiceError,match="result_changed"):
        check()
    assert original==a.notes.read_bytes()


def test_refusal_precedes_delayed_analysis(case,monkeypatch):
    a,row,check,provider,ledger,store,studio,result=case
    a.stop_followup()
    with monkeypatch.context() as m:
        m.setattr(history,"identify",Mock(side_effect=ValueError()))
        with pytest.raises(ValueError):
            check()
    assert history.describe(row,a,None,None)["can_retry"]
    ledger.settle.assert_not_called()
    check(True)
    provider.result.assert_awaited_once()
    assert history.describe(row,a,None,None)["commercial"]=="Declined"
    assert history.verified(a,row)[0].evidence.stopped
    assert not a.pending.exists()


def test_withdrawal_precedes_cost_and_recovery(case):
    a,row,check,provider,ledger,store,studio,result=case
    provider.result.return_value=result.model_copy(update=dict(cents=None,
        turns=[Turn(role="user",content="Stop recording.")]))
    with pytest.raises(VoiceError,match="withdrawn"):
        check()
    store.withdraw.assert_called_once()
    ledger.settle.assert_not_called()
    with pytest.raises(VoiceError):
        check()
    provider.result.assert_awaited_once()
    assert not a.pending.exists() and not a.notes.exists()
    view=history.describe(row,a,None,None)
    assert not any(view[k] for k in ("can_fetch","can_read","can_retry"))


def test_results_gate_and_pin(case):
    a,row,check,provider,ledger,store,studio,result=case
    studio.results_access=False
    with pytest.raises(Problem):
        check()
    studio.results_access=True
    row["context"]["configuration"]="changed"
    with pytest.raises(VoiceError):
        check()
    provider.result.assert_not_awaited()
    ledger.reserve.assert_not_called()


def test_calendar_context_mock_and_draft():
    m=Synthetic()
    assert not history.calendar_approved(m.studio)
    text=Path("docs/emma-revision.txt").read_text(encoding="utf-8")
    assert text.count("{{berlin_calendar}}")==1
    for s in ("Never calculate a weekday","one useful question","Keep unknowns open",
              "never assent","pending confirmation","If interrupted","Do not silently substitute"):
        assert s in text
    sent=[]
    def capture(req):
        sent.append(json.loads(req.content)["retell_llm_dynamic_variables"])
        return m.reply(req)
    m.adapter.transport=httpx.MockTransport(capture)
    p="HR Manager"
    asyncio.run(m.adapter.create(m.report,p,uuid4().hex))
    cal=Calendar()
    days=snapshot(cal,NOW,[dict(slot=t.isoformat(),free=ok) for t,ok in cal.cells(NOW)])
    m.adapter.calendar_snapshot=days
    asyncio.run(m.adapter.create(m.report,p,uuid4().hex))
    from dataclasses import replace
    m.adapter.creds=replace(m.creds,development=True)
    asyncio.run(m.adapter.create(m.report,p,uuid4().hex))
    assert sent==[variables(p),variables(p),dict(variables(p),berlin_calendar=days)]
    assert "Sunday 03 January 2027 | closed" in days and len(days)<3000


def test_caption_cue():
    turns=[dict(role="user",content="A tasting January third at ten in the morning."),
           dict(role="agent",content="Which year?"),dict(role="user",content="2027.")]
    cue=operator_cue(turns,"HR Manager",NOW)
    assert "Sunday 2027-01-03 10:00 Closed" in cue
    assert not operator_cue(turns[:-1],"HR Manager",NOW)

