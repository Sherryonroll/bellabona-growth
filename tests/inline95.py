"""Fixture launcher with no real voice transport, billing, or audio."""
from dataclasses import replace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import httpx
from app.voice.provider import HostedRetell
from tools import inline_emma as inline
from tools.showcase import main
from tests.voice_fixture import Mock as Fixture


if __name__=="__main__":
    fixture=Fixture()
    workspace=str(uuid4())
    s=inline.Inline()
    s.workspace=lambda:workspace
    ledger=Mock()
    ledger.balance.return_value=(300,700000)
    s.ledger_factory=lambda *a:ledger
    creds=replace(fixture.creds,development=True)
    s.snapshot=lambda:("Stored",fixture.report)
    def adapter(c,r):
        return HostedRetell(c,r,transport=httpx.MockTransport(fixture.reply))
    with patch.object(inline,"profile",lambda:(creds,fixture.report)),patch.object(
        inline,"verify_profile",AsyncMock(return_value=fixture.report)),patch.object(inline,"HostedRetell",adapter):
        main("unified",emma=s)
    assert not fixture.creates and not fixture.reads
    ledger.reserve.assert_not_called()
