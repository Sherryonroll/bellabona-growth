"""Synthetic regression for a created V0 call that never joined."""
import asyncio
import hashlib
import json
import time

import httpx
import pytest

from app.voice.provider import Retell, VoiceError
from app.voice.vault import parse
from tests.test_voice import fixture_report, WORKSPACE, ORIGIN

RECEIPT = "b" * 32
META = {"simulation_ref": hashlib.sha256(RECEIPT.encode()).hexdigest()}
ICE = ["stun:stun.l.google.com:19302", "stun:stun.cloudflare.com:3478"]


def adapter(reply):
    return Retell(parse(b"agent_mock\nsynthetic-only-key", "f"*64), httpx.MockTransport(reply))


def gateway_response(call_id="call_fixture", lifetime_ms=7_800_000):
    # Mirror both relay entries and both STUN addresses, using only fixture credentials.
    return dict(call_id=call_id, access_token="fixture_only", transport="gateway",
                expires_at=int(time.time()*1000)+lifetime_ms, gateway_ip="192.0.2.1",
                ice_servers=[
                    {"urls":"turn:fixture.retellai.com:3478?transport=udp", "credential":"fake", "username":"fixture"},
                    {"urls":"turns:fixture.retellai.com:443", "credential":"fake", "username":"fixture"},
                    {"urls":ICE[0]}, {"urls":ICE[1]}])


def create_from(data):
    def reply(request):
        assert request.method == "POST" and request.url.path == "/v3/create-web-call"
        return httpx.Response(201, json=data)
    return asyncio.run(adapter(reply).create(fixture_report(duration_ms=238000), "HR Manager", RECEIPT))


@pytest.mark.parametrize("lifetime", [7_800_000, 900_001, 3_600_000, 30_000, 1])
def test_provider_lifetime_independent_of_permit_and_call(monkeypatch, lifetime):
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now)
    data = gateway_response(lifetime_ms=lifetime)
    join = create_from(data)
    assert join.expires_at == int(now*1000)+lifetime
    assert join.model_dump(exclude_none=True) == {k:v for k,v in data.items() if k != "gateway_ip"}


@pytest.mark.parametrize("case,reason", [
    ("missing","expiry_missing"), ("null","expiry_malformed"), ("text","expiry_malformed"),
    ("float","expiry_malformed"), ("bool","expiry_malformed"), ("seconds","expiry_units"),
    ("relative","expiry_units"), ("micros","expiry_units"), ("expired","expiry_elapsed"),
    ("exact","expiry_elapsed"), ("overflow","expiry_units")])
def test_invalid_expiry_categories(case, reason):
    data = gateway_response()
    end = data.pop("expires_at")
    if case != "missing":
        data["expires_at"] = {"null":None, "text":str(end), "float":end+0.5, "bool":True,
                              "seconds":end//1000, "relative":7800000, "micros":end*1000,
                              "expired":end-8000000,
                              "exact":int(time.time()*1000), "overflow":2**54}[case]
    with pytest.raises(VoiceError, match="^"+reason+"$"):
        create_from(data)


def test_late_ledger_expiry():
    join = create_from(gateway_response())
    with pytest.raises(VoiceError, match="expiry_elapsed"):
        join.check_expiry(join.expires_at+1)


def join(url, status=201):
    def reply(request):
        assert request.url.path == "/v3/create-web-call" and request.method == "POST"
        body = json.loads(request.content)
        assert type(body["agent_version"]) is int and body["agent_version"] == 0
        assert body["metadata"] == META
        return httpx.Response(status, json=dict(call_id="call_fixture", access_token="mock",
            expires_at=int(time.time()*1000)+300000, transport="gateway",
            ice_servers=[{"urls":ICE[0]}, {"urls":url}]))
    return asyncio.run(adapter(reply).create(fixture_report(), "HR Manager", RECEIPT))


def test_two_stun_join():
    assert [s.urls for s in join(ICE[1]).ice_servers] == ICE


@pytest.mark.parametrize("url", [ICE[1]+"/", ICE[1]+"?transport=tcp", "stun:stun.cloudflare.com:443",
    "stun:stun.cloudflare.com.evil.test:3478", "turn:stun.cloudflare.com:3478", [ICE[1],"stun:localhost"]])
def test_unapproved_ice(url):
    with pytest.raises(VoiceError, match="^join_ice$"):
        join(url)


def failed_call(**changes):
    return dict(call_type="web_call", agent_version=0, agent_id="agent_mock", call_id="call_fixture",
                metadata=META, call_status="error", disconnection_reason="error_user_not_joined",
                duration_ms=0, start_timestamp=123, end_timestamp=123,
                call_cost={"combined_cost":0, "total_duration_seconds":0, "product_costs":[]}) | changes


def lookup(data, duplicate=False):
    paths = []
    def reply(request):
        paths.append(request.url.path)
        if request.method == "POST":
            assert paths == ["/v3/list-calls"]
            assert json.loads(request.content) == {"filter_criteria":{"metadata":[dict(
                key="simulation_ref", type="string", op="eq", value=META["simulation_ref"])]},"limit":2}
            return httpx.Response(200, json=dict(items=[failed_call()]*(2 if duplicate else 1), has_more=False))
        assert request.method == "GET" and paths[-1] == "/v2/get-call/call_fixture"
        return httpx.Response(200, json=data)
    async def read():
        provider = adapter(reply)
        provider.receipt = RECEIPT
        report = fixture_report()
        call = await provider.lookup(report)
        return await provider.result(report, call)
    return asyncio.run(read())


def test_unjoined_receipt_only():
    result = lookup(failed_call())
    assert result.unjoined and result.cents == result.duration_ms == 0 and not result.turns
    with pytest.raises(VoiceError):
        lookup(failed_call(), duplicate=True)


@pytest.mark.parametrize("change", [
    {"metadata":{}}, {"agent_version":False}, {"agent_id":"other"}, {"call_id":"another"},
    {"call_status":"registered"}, {"disconnection_reason":"other"}, {"duration_ms":1},
    {"call_cost":{}}, {"call_cost":{"combined_cost":0}}, {"call_cost":{"combined_cost":1,"total_duration_seconds":0}},
    {"end_timestamp":124}, {"recording_url":"private"}, {"transcript":"private"}, {"duration_ms":False},
    {"call_cost":{"combined_cost":0,"total_duration_seconds":0,"product_costs":[{}]}},
])
def test_inconclusive_receipt_held(change):
    with pytest.raises(VoiceError):
        lookup(failed_call(**change))


def test_voice_policy_scoped_to_authorized_page():
    from app.main import create_app
    from app.voice.studio import Studio
    from app.voice.provider import HostedRetell
    from uuid import uuid4

    async def check():
        report = fixture_report()
        studio = Studio(lambda: WORKSPACE, lambda: ("Stored", report))
        creds = parse(b"agent_mock\nsynthetic-only-key", "f"*64)
        studio.adapter = HostedRetell(creds, report, transport=httpx.MockTransport(lambda req: pytest.fail()))
        studio.adapter.mocked = False  # Exercise the live page headers only. No real transport exists.
        app = create_app(voice=studio)
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1",9000))
        async with app.router.lifespan_context(app), httpx.AsyncClient(transport=transport, base_url=ORIGIN) as c:
            await c.post("/session", data={"launch":app.state.access.launch}, headers={"origin":"null"})
            session = app.state.access.sessions[c.cookies["growth_session"]]
            session.workspace = str(uuid4())
            locked = await c.get("/voice")
            assert "microphone=()" in locked.headers["permissions-policy"]
            assert "retellai.com" not in locked.headers["content-security-policy"]
            session.workspace = WORKSPACE
            headers = (await c.get("/voice")).headers
            assert headers["permissions-policy"] == "microphone=(self), camera=()"
            assert headers["content-security-policy"].split("connect-src ")[1] == "'self' https://api.retellai.com/webrtc-proxy/"
            assert headers["cache-control"] == "no-store"
    asyncio.run(check())


@pytest.mark.parametrize("states", [
    ["registered","ongoing"], ["registered"]*4, ["ended"], ["error"], ["wrong"]])
def test_monitor_admission_scoped_and_bounded(states):
    from app.voice.provider import HostedRetell
    reads = []
    def reply(request):
        assert request.method == "GET" and request.url.path == "/v2/get-call/call_fixture"
        current = states[len(reads)]
        reads.append(current)
        return httpx.Response(200, json=failed_call(call_status=current if current != "wrong" else "ongoing",
            metadata=META if current != "wrong" else {}))
    creds = parse(b"agent_mock\nsynthetic-only-key", "f"*64)
    provider = HostedRetell(creds, fixture_report(), transport=httpx.MockTransport(reply))
    provider.receipt = RECEIPT
    if states[-1] == "ongoing":
        asyncio.run(provider.wait_for_ongoing("call_fixture"))
    else:
        with pytest.raises(VoiceError):
            asyncio.run(provider.wait_for_ongoing("call_fixture"))
    assert reads == states


def test_error_code_sanitization():
    from app.voice.studio import start_failure
    assert start_failure("http_403").code == "create_http_403"
    assert start_failure("http_403 PRIVATE_BODY").code == "create_response"
    assert "PRIVATE_BODY" not in start_failure("PRIVATE_BODY").message
