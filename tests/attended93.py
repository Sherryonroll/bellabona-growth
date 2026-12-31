"""Isolated test entry only. No credential lookup, WebRTC or microphone."""
import os
import time
from uuid import uuid4

import httpx
from tests.voice_fixture import Mock
from app.voice.provider import HostedRetell
from tools.showcase import main

if __name__=="__main__":
    mock=Mock()
    mock.call="call_fixture"
    calendar=os.environ.get("GROWTH_TEST_TALK_PAGE")=="1"
    if calendar:
        workspace=str(uuid4())
        mock.studio.workspace=lambda:workspace
        mock.studio.deadline=time.monotonic()+120
        from dataclasses import replace
        mock.studio.adapter=HostedRetell(replace(mock.creds,development=True),mock.report,transport=httpx.MockTransport(mock.reply))
        mock.studio.development_pin=mock.report.configuration
    main("unified",emma=mock.studio)
    if calendar:
        assert not mock.creates and not mock.reads
    else:
        assert mock.creates==1 and (os.environ.get("GROWTH_TEST_CLOSE")=="1" or mock.reads>=1)
        assert not any(r.withdrawn for r in mock.studio.reviews.values())

