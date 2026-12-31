"""No provider, microphone, launch file or real secrets involved."""
import asyncio
import time
from uuid import uuid4

import httpx
import pytest

from app.core import Settings
from app.main import create_app
from app.voice.provider import Retell, Result, VoiceError
from app.voice.studio import Studio
from app.voice.vault import parse
from app.voice.verify import Report

ROOT = "/api/v1/voice"
ORIGIN = Settings().origin
WORKSPACE = str(uuid4())
SECRET = "synthetic-only-key"


def fixture_report(**overrides):
    fields = dict(checked=int(time.time()), credential="f"*64, configuration="e"*64, version=0,
                  published=False, language="en-US", voice="Willa", provider="platform",
                  engine="retell-llm", engine_version=0, model="tell-1", storage="everything",
                  retention_days=1, signed_urls=True, duration_ms=240000, input_guards=1,
                  output_guards=9, extraction_fields=0, webhook=False, memory=False,
                  external_tools=False, detail_errors=[], memory_reported=True, jailbreak_filter=True,
                  advice_filter=True, has_welcome=True, has_prompt=True, end_call_tool=True, scenario_inputs=True, extra_charges=False)
    return Report(**(fields | overrides))


def test_studio():
    asyncio.run(exercise())


async def exercise():
    calls = []
    meta = {}
    def reply(request):
        calls.append(request.url.path)
        if request.method == "POST":
            import json
            body = json.loads(request.content)
            meta.update(body["metadata"])
            assert body["agent_version"] == 0
            assert body["agent_override"]["agent"]["max_call_duration_ms"] == 240000
            assert body["agent_id"] == "agent_mock"
            assert WORKSPACE not in request.content.decode()
            return httpx.Response(201, json=dict(call_id="call_test", access_token="temporary",
                ice_servers=[], transport="gateway", expires_at=int(time.time()*1000)+30000,
                private=SECRET))
        return httpx.Response(200, json=dict(call_id="call_test", metadata=meta, call_status="ended", call_type="web_call",
            agent_id="agent_mock", agent_version=0, duration_ms=30000, call_cost={"combined_cost": 5.2},
            transcript_object=[{"role":"user","content":"We have a canteen."}],
            call_analysis={"call_summary":"Booked a real appointment", "custom_analysis_data":{"approved":True}},
            recording_multi_channel_url="https://retellai.s3.us-west-2.amazonaws.com/mock.wav?sig=private"))

    provider = Retell(parse(b"agent_mock\nsynthetic-only-key","f"*64), httpx.MockTransport(reply))
    report = fixture_report()
    studio = Studio(lambda: WORKSPACE, lambda: ("Stored", report))
    app = create_app(voice=studio)
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 9000))
    async with app.router.lifespan_context(app), httpx.AsyncClient(transport=transport, base_url=ORIGIN) as c:
        assert (await c.get("/voice")).status_code == 401
        access = app.state.access
        await c.post("/session", data={"launch": access.launch}, headers={"origin":"null"})
        session = access.sessions[c.cookies["growth_session"]]
        assert (await c.get(ROOT)).status_code == 403
        session.workspace = WORKSPACE
        page = await c.get("/voice")
        assert "microphone=()" in page.headers["permissions-policy"]
        assert "api.retellai.com" not in page.headers["content-security-policy"]
        assert "Voice Studio" in page.text and page.headers["cache-control"] == "no-store"
        status = (await c.get(ROOT)).json()
        assert status["version"] == 0 and not status["live_enabled"] and status["voice"] == "Willa"
        assert not calls and not any(s in str(status) for s in [SECRET, "agent_mock", WORKSPACE, report.configuration])
        body = dict(scenario="lindenwerk-v2",revision=session.campaign.revision, persona="Finance Manager", approved=True)
        assert (await c.post(ROOT+"/review", json=body)).status_code == 403
        c.headers.update({"origin":ORIGIN,"x-csrf-token":session.csrf})
        assert (await c.post(ROOT+"/review", json=body,headers={"origin":"https://invalid.test"})).status_code == 403
        assert (await c.post(ROOT+"/review", json=body | {"company":"arbitrary"})).status_code == 422
        assert (await c.post(ROOT+"/review", json=body | {"scenario":"lindenwerk-v1"})).status_code == 422
        review = (await c.post(ROOT+"/review",json=body)).json()
        start = dict(review=review["review"], microphone=True, recording=True, hosted=True)
        async def submit(**changes):
            return await c.post(ROOT+"/sessions", json=start | changes)
        assert (await submit()).status_code == 403 and not calls
        studio.adapter = provider
        studio.reviewed = report.configuration
        studio.remaining = 0
        assert (await submit()).status_code == 429
        studio.remaining = 600
        for field in ("hosted", "microphone", "recording"):
            assert (await submit(**{field:False})).status_code == 403
        original = report
        report = original.model_copy(update={"memory":True})
        assert (await submit()).status_code == 409
        report = original
        assert not calls
        results = await asyncio.gather(submit(), submit())
        assert sorted(r.status_code for r in results) == [200, 409]
        token = next(r for r in results if r.status_code == 200)
        assert token.json()["access_token"] == "temporary"
        assert SECRET not in token.text and "agent_mock" not in token.text
        assert calls == ["/v3/create-web-call"]
        session.workspace = str(uuid4())
        assert (await c.post(ROOT+"/finish",json={"review":start["review"]})).status_code == 403
        session.workspace = WORKSPACE
        async def finish():
            return await c.post(ROOT+"/finish", json={"review":start["review"]})
        outcome = await finish()
        assert outcome.status_code == 200
        assert not any(v in outcome.text for v in ["Booked", "sig=", SECRET, WORKSPACE, "agent_mock"])
        assert outcome.json()["booking"] == "none" and not outcome.json()["qualified"]
        assert (await finish()).json() == outcome.json() and len(calls) == 2
        assert studio.remaining == 594
        assert (await submit()).status_code == 409
        for payload in ({},{"confirmation":"end"},{"confirmation":"spoken"}):
            rejected=await c.post(ROOT+"/discard",json={"review":start["review"],**payload})
            assert rejected.status_code in (403,422)
            assert (await finish()).json()==outcome.json()
        assert (await c.post(ROOT+"/discard", json={"review":start["review"],"confirmation":"withdraw-and-delete"})).json()["local_deleted"]
        assert (await finish()).status_code == 409
        assert (await c.post(ROOT+"/recording", json={"review":start["review"]})).status_code == 404
        start["review"] = (await c.post(ROOT+"/review", json=body)).json()["review"]
        assert (await c.post(ROOT+"/cancel", json={"review":start["review"]})).status_code == 200
        assert (await submit()).status_code == 403
        start["review"] = (await c.post(ROOT+"/review", json=body)).json()["review"]
        session.campaign = session.campaign.model_copy(update={"revision":"0"*32})
        assert (await submit()).status_code == 409
        assert len(calls) == 2


def test_reject_network_transport():
    with pytest.raises(VoiceError):
        Retell(parse(b"test\nsynthetic", "f"*64), None)


@pytest.mark.parametrize("change", [
    {"access_token":SECRET}, {"call_id":"../bad"}, {"expires_at":1},
    {"transport":"unknown"}, {"ice_servers":[{"urls":"turn:other.test:443"}]},
])
def test_unsafe_join_rejected(change):
    def reply(request):
        body = dict(call_id="call_fixture", access_token="mock", expires_at=int(time.time()*1000)+30000,
                    transport="gateway", ice_servers=[])
        return httpx.Response(201, json=body | change)
    adapter = Retell(parse(b"agent_mock\nsynthetic-only-key","f"*64), httpx.MockTransport(reply))
    with pytest.raises(VoiceError) as err:
        asyncio.run(adapter.create(fixture_report(), "Office Manager"))
    assert SECRET not in str(err.value)


@pytest.mark.parametrize("url", ["http://localhost/a.wav", "https://other.test/recording.wav?sig=a",
    "https://retellai.s3.us-west-2.amazonaws.com/mock.wav?sig=test"])
def test_recording_refuses_untrusted_urls_and_redirects(url):
    def reply(request):
        assert request.url.host == "retellai.s3.us-west-2.amazonaws.com"
        assert "authorization" not in request.headers
        return httpx.Response(302, headers={"location":"https://other.test"})
    adapter = Retell(parse(b"agent_mock\nsynthetic-only-key","f"*64), httpx.MockTransport(reply))
    with pytest.raises(VoiceError):
        asyncio.run(adapter.download(Result(duration_ms=1200, cents=0, turns=[], recording=url)))
