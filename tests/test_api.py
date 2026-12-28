import asyncio
import json
from uuid import uuid4

import httpx
import pytest


from app.core import Settings
from app.evidence import scenarios
from app.main import create_app
from app.ollama import Ollama

BASE = "/api/v1/"
URL = BASE + "intelligence/analyse"
pytestmark = pytest.mark.anyio
CONFIG = Settings()
ORIGIN = CONFIG.origin


class Stub:
    mode = "ok"

    def __init__(self):
        self.calls = []

    async def __call__(self, request):
        if request.url.path != "/api/chat":
            return httpx.Response(200, json={"models": [{"name": CONFIG.ollama_model}]})
        body = json.loads(request.content)
        self.calls.append(body)
        if self.mode == "timeout":
            raise httpx.ReadTimeout("PRIVATE")
        if self.mode == "offline":
            raise httpx.ConnectError("PRIVATE")
        if self.mode == "slow":
            await asyncio.sleep(.4)
        sources = json.loads(body["messages"][1]["content"])
        labels = [("local", 180), ("benefits", None), ("hiring", None)]
        result = {"observations": [{"source": s["source"], "kind": k, "count": n}
                                   for s, (k, n) in zip(sources, labels)]}
        if self.mode == "action":
            result["suggested_internal_action"] = "send"
        if self.mode == "buyer":
            result["decision_maker_name"] = "Invented"
        if self.mode == "count":
            result["observations"][0]["count"] = 999
        content = {"empty": "", "bad": "not JSON", "refusal": "I cannot help"}.get(self.mode, json.dumps(result))
        return httpx.Response(200, json={"done": self.mode != "incomplete", "done_reason": "stop",
            "message": {"content": content, "role": "assistant", "thinking": "PRIVATE"},
            "load_duration": 2000000, "eval_duration": 3000000})


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def setup():
    stub = Stub()
    app = create_app(CONFIG, Ollama(CONFIG, httpx.MockTransport(stub)))
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 9000))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=transport, base_url=ORIGIN) as client:
            client.access = app.state.access
            yield client, stub


async def login(client):
    access = client.access
    response = await client.post("/session", data={"launch": access.launch}, headers={"origin": "null"})
    assert response.status_code == 200
    key = client.cookies["growth_session"]
    client.headers.update({"origin": ORIGIN, "x-csrf-token": access.sessions[key].csrf})
    return (await client.get(BASE + "campaign")).json()


def submission(campaign):
    return {"text": scenarios(campaign["city"])[0]["text"], "revision": campaign["revision"],
            "submission": str(uuid4())}


async def test_crm_requires_session_csrf_and_survives_outage(setup, monkeypatch):
    client, stub = setup
    assert (await client.get("/crm")).status_code == 401
    for path in ["crm/search", "crm/move"]:
        assert (await client.post(BASE + path, json={})).status_code == 401
    await login(client)
    assert (await client.get("/crm")).status_code == 200
    assert (await client.post(BASE + "crm/move", json={}, headers={"x-csrf-token": "no"})).status_code == 403
    assert (await client.post(BASE + "crm/search", json={"admin": True})).status_code == 422

    def offline(*args):
        raise OSError("PRIVATE")

    monkeypatch.setattr("app.crm.execute", offline)
    response = await client.post(BASE + "crm/search", json={})
    assert response.status_code == 503 and "PRIVATE" not in response.text
    assert (await client.get("/")).status_code == 200
    assert not stub.calls


@pytest.mark.parametrize("city", ["", "one1", "<b>", "New  York", "a" * 49, 42])
async def test_invalid_city(setup, city):
    client, _ = setup
    current = await login(client)
    assert (await client.put(BASE + "campaign", json=dict(city=city, persona=current["persona"],
                                                   revision=current["revision"]))).status_code == 422


async def test_revisions_and_isolation(setup):
    client, stub = setup
    old = await login(client)
    assert old["city"] == "Nuremberg"
    assert (await client.get(BASE + "health/ollama")).json()["model"] == "Available"
    async def change(c, city, persona):
        return await client.put(BASE + "campaign", json=dict(city=city, persona=persona, revision=c["revision"]))
    assert (await change(old, "Hamburg", "Untrusted")).status_code == 422
    finance = (await change(old, "Nuremberg", "Finance / CFO")).json()
    assert finance["run"] == old["run"] and finance["revision"] != old["revision"]
    assert (await client.post(URL, json=submission(finance))).json()["result"]["recommended_buyer_role"] == "Finance / CFO"
    new = (await change(finance, "Fürth", finance["persona"])).json()
    assert new["run"] != old["run"] and (await change(old, "Berlin", old["persona"])).status_code == 409
    assert (await client.post(URL, json=submission(old))).status_code == 409
    second = await login(client)
    assert second["city"] == "Nuremberg" and second["revision"] != old["revision"]
    assert (await client.post(URL, json=submission(new))).status_code == 409
    assert (await client.post(URL, json=submission(second))).status_code == 200
    assert len(stub.calls) == 2 and all(len(call["messages"]) == 2 for call in stub.calls)


async def test_authenticated_dashboard(setup):
    client, _ = setup
    await login(client)
    page = await client.get("/")
    assert page.status_code == 200 and "Nuremberg" in page.text and "AI Intelligence Lab" in page.text
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert page.headers["cache-control"] == "no-store"


async def test_boundary(setup):
    client, stub = setup
    assert (await client.get(BASE + "campaign")).status_code == 401
    assert (await client.post("/session", data={"launch": "wrong"}, headers={"origin": "null"})).status_code == 403
    data = submission(await login(client))
    for headers in [{"origin": "https://invalid.example"}, {"host": "evil.invalid"}, {"x-csrf-token": "bad"}]:
        assert (await client.post(URL, json=data, headers=headers)).status_code == 403
    assert (await client.post(URL, content="x" * 9000, headers={"content-type": "application/json"})).status_code == 413
    assert (await client.post(URL, content="broken", headers={"content-type": "application/json"})).status_code == 422
    for extra in [{"text": "a" * 901}, {"text": "😃" * 400}, {"text": " "}, {"admin": True}]:
        assert (await client.post(URL, json=data | extra)).status_code == 422
    assert not stub.calls


@pytest.mark.parametrize(("mode", "code"), [
    ("bad", 502), ("action", 502), ("buyer", 502), ("count", 502), ("refusal", 502),
    ("empty", 502), ("incomplete", 502), ("timeout", 504), ("offline", 503), ("ok", 200)])
async def test_analysis(setup, mode, code):
    client, stub = setup
    stub.mode = mode
    data = submission(await login(client))
    response = await client.post(URL, json=data)
    assert response.status_code == code and "PRIVATE" not in response.text
    if code != 200:
        assert response.headers["x-request-id"] == response.json()["request_id"]
        assert "result" not in response.json()
    assert (await client.post(URL, json=data)).status_code == 409 and len(stub.calls) == 1


@pytest.mark.parametrize("city,persona", [("Berlin", "Office Manager"), ("Nuremberg", "Procurement")])
async def test_concurrent_and_stale(setup, city, persona):
    client, stub = setup
    stub.mode = "slow"
    current = await login(client)
    first = asyncio.create_task(client.post(URL, json=submission(current)))
    for _ in range(100):
        if stub.calls:
            break
        await asyncio.sleep(.005)
    assert (await client.post(URL, json=submission(current))).status_code == 429
    assert (await client.get(BASE + "health")).status_code == 200
    change = dict(city=city, persona=persona, revision=current["revision"])
    assert (await client.put(BASE + "campaign", json=change)).status_code == 200
    assert (await first).status_code == 409
    assert len(stub.calls) == 1


async def test_disconnect_releases_slot(setup):
    from app.campaign import Session
    from app.evidence import Analysis
    from app.intelligence import Intelligence
    from app.core import Problem

    _, stub = setup
    stub.mode = "slow"
    provider = Ollama(CONFIG, httpx.MockTransport(stub))
    service = Intelligence(provider)
    session = Session()

    async def disconnected():
        return True

    try:
        body = Analysis(**submission(session.campaign.model_dump()))
        with pytest.raises(Problem) as failure:
            await service.analyse(session, body, disconnected)
        assert failure.value.code == "cancelled" and not service.slot.locked()
    finally:
        await provider.close()


@pytest.mark.parametrize("mode,expected", [
    ("offline", ("Unavailable", "Not tested")),
    ("missing", ("Available", "Not configured")),
])
async def test_degraded_health(mode, expected):
    async def respond(request):
        if mode == "offline":
            raise httpx.ConnectError("fixture")
        return httpx.Response(200, json={"models": []})

    model = Ollama(CONFIG, httpx.MockTransport(respond))
    app = create_app(CONFIG, model)
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 9000))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=transport, base_url=ORIGIN) as client:
            client.access = app.state.access
            await login(client)
            assert (await client.get("/")).status_code == 200
            data = (await client.get(BASE + "health/ollama")).json()
            assert (data["ollama"], data["model"]) == expected


async def test_cross_session_revision_and_expiry(setup):
    client, stub = setup
    first = await login(client)
    old_token = client.headers["x-csrf-token"]
    second = await login(client)
    data = submission(second)
    assert (await client.post(URL, json=data, headers={"x-csrf-token": old_token})).status_code == 403
    assert (await client.post(URL, json=submission(first))).status_code == 409
    client.access.sessions[client.cookies["growth_session"]].expires = 0
    assert (await client.post(URL, json=data)).status_code == 401
    assert not stub.calls

async def test_research_access_stale_read_and_recovery(setup,monkeypatch):
    from app.research import api
    client,_=setup
    assert (await client.get("/research")).status_code==401
    assert (await client.get(BASE+"research")).status_code==401
    c=await login(client)
    assert (await client.get("/research")).status_code==200
    assert (await client.post(BASE+"research",json={},headers={"x-csrf-token":"bad"})).status_code==403
    def down(*args):
        raise OSError("sensitive connection data")
    monkeypatch.setattr(api,"read",down)
    result=await client.get(BASE+"research")
    assert result.status_code==503 and "sensitive" not in result.text
    def late(*args):
        import time
        time.sleep(.15)
        return {"old":"private"}
    monkeypatch.setattr(api,"read",late)
    task=asyncio.create_task(client.get(BASE+"research?brief=true"))
    await asyncio.sleep(.035)
    assert (await client.put(BASE+"campaign",json={"city":"Hamburg","persona":c["persona"],"revision":c["revision"]})).status_code==200
    result=await task
    assert result.status_code==200 and "private" not in result.text
    assert (await client.post(BASE+"research",json={**submission(c),"city":c["city"],"persona":c["persona"],
        "request":str(uuid4())})).status_code==422
    assert (await client.post(BASE+"research",json={"revision":c["revision"],"city":c["city"],
        "persona":c["persona"],"request":str(uuid4())})).status_code==409
