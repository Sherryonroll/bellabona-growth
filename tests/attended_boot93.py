"""Launcher smoke test with no provider credentials, browser audio or external transport."""
import asyncio
import os
import re
from uuid import uuid4

import httpx
from tools.attended import configure


async def smoke():
    configure(attended=True)
    os.environ["GROWTH_ISOLATED_TEST"]="1"
    from app.voice.live import HostedRetell
    from app.voice.vault import VAULT
    from app import demo_paths
    from app.research import store
    from tests.voice_fixture import Mock
    from tools.unified import build
    assert VAULT == demo_paths.resource("retell")
    assert store.DB=="bb_s82_stage"
    mock=Mock()
    workspace=str(uuid4())
    mock.studio.workspace=lambda:workspace

    def blocked(request):
        raise AssertionError("Unexpected provider access")

    mock.studio.adapter=HostedRetell(mock.creds,mock.report,transport=httpx.MockTransport(blocked))
    assert mock.studio.hosted and mock.studio.origin=="synthetic"
    app,pilot,_=build(mock.studio)
    origin="http://127.0.0.1:8787"
    transport=httpx.ASGITransport(app=app,client=("127.0.0.1",55555))
    async with httpx.AsyncClient(transport=transport,base_url=origin) as client:
        res=await client.post("/session",data={"launch":pilot},headers={"origin":"null"})
        assert res.status_code==200,res.status_code
        talk=await client.get("/voice?talk=1")
        sim=await client.get("/voice")
        assert 'id="roleNotes"' in talk.text and 'id="s7"' in talk.text,talk.status_code
        assert 'microphone=()' in sim.headers["permissions-policy"]
        assert 'microphone=()' in talk.headers["permissions-policy"]
        def csrf(response):
            return re.search('name="csrf" content="([^"]+)"',response.text)[1]
        assert csrf(sim)!=csrf(talk)
        for page,status in [(sim,403),(talk,200)]:
            res=await client.post("/attended/api/v1/booking/availability",json={},
                headers={"origin":origin,"x-csrf-token":csrf(page)})
            assert res.status_code==status,res.status_code
        history=await client.get("/crm?view=voice&talk=1")
        assert csrf(history)==csrf(talk)
        assert not mock.creates and not mock.reads
    print("PASS attended imports, staged data, isolated calendars, CSRF, history. Zero provider requests.")


if __name__=="__main__":
    asyncio.run(smoke())
