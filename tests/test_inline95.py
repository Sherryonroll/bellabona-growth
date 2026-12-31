import asyncio
from dataclasses import replace
from unittest.mock import Mock, AsyncMock
from uuid import uuid4

import httpx
import pytest

from app.campaign import Session
from app.core import Problem
from app.voice import studio
from app.voice.provider import HostedRetell
from tests.voice_fixture import Mock as Fixture
from tools import inline_emma as inline


def test_repeated_permits(monkeypatch):
    asyncio.run(permits(monkeypatch))


async def permits(monkeypatch):
    fixture=Fixture()
    creds=replace(fixture.creds,development=True)
    monkeypatch.setattr(inline,"profile",lambda:(creds,fixture.report))
    check=AsyncMock(return_value=fixture.report)
    monkeypatch.setattr(inline,"verify_profile",check)
    def adapter(c,r):
        a=HostedRetell(c,r,transport=httpx.MockTransport(fixture.reply))
        a.recheck=AsyncMock()
        return a
    monkeypatch.setattr(inline,"HostedRetell",adapter)
    s=inline.Inline()
    session=Session(workspace=str(uuid4()))
    s.workspace=lambda:session.workspace
    s.calendar_source=lambda scope:"Berlin test snapshot"
    ledger=Mock()
    s.ledger_factory=lambda *a:ledger
    s.archive_factory=lambda *a:Mock()
    ledger.balance.return_value=(420,645000)
    assert s.status(session)["possible"] and not s.adapter
    check.assert_not_called()
    permit=inline.Permit(prepaid=400,billing=True,authorize=True,approved=True,
                         persona="HR Manager",scenario="lindenwerk-v2",revision=session.campaign.revision)
    with pytest.raises(Problem):await s.authorize(session,permit.model_copy(update={"billing":False}))
    check.assert_not_called()
    old=(await s.authorize(session,permit))["review"]
    current=(await s.authorize(session,permit))["review"]
    with pytest.raises(Problem):s.find(session,old)
    with pytest.raises(Problem):s.find(Session(workspace=session.workspace),current)
    consent=studio.Consent(review=current,microphone=True,recording=True,hosted=True)
    with pytest.raises(Problem):await s.start(session,consent.model_copy(update={"microphone":False}))
    ledger.reserve.assert_not_called()
    await s.start(session,consent)
    with pytest.raises(Problem):await s.start(session,consent)
    with pytest.raises(Problem):await s.authorize(session,permit)
    s.active=None  # model the transition after settlement, not another call while active
    ledger.balance.return_value=(0,0)
    with pytest.raises(Problem):await s.authorize(session,permit)
    ledger.balance.return_value=(300,400000)
    nxt=(await s.authorize(session,permit.model_copy(update={"prepaid":205})))["review"]
    assert s.remaining==205
    await s.start(session,consent.model_copy(update={"review":nxt}))
    assert fixture.creates==ledger.reserve.call_count==2
    assert {v.args[0] for v in ledger.reserve.call_args_list}=={current,nxt}

