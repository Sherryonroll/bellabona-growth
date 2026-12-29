"""Synthetic fixtures only. Two independent workers use the disposable local stage."""
from concurrent.futures import ThreadPoolExecutor
import asyncio
import json
import time
import tempfile
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
from app.campaign import Session
from app.core import Problem
from app.voice.archive import Archive
from app.voice.ledger import Ledger, VoiceError
from app.voice.provider import HostedRetell
from app.voice.studio import Studio, Approval, Consent
from app.voice.verify import inspect_agent, EMMA
from app.voice.vault import parse, dpapi


def deny(fn, *args):
    try:
        fn(*args)
    except VoiceError:
        return
    raise AssertionError("Unexpected success")


def exercise():
    ws, run, key = [uuid4().hex for _ in range(3)]
    def connect():
        return Ledger(ws, run, stage=True)

    def attempt(_):
        try:
            connect().reserve(key, 600, {"simulation": True}, 238000)
            return True
        except VoiceError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(attempt, range(2))) == 1
    db = connect()
    assert db.remaining() == 0
    deny(db.reserve, uuid4().hex, 600, {}, 238000)
    deny(Ledger(ws, uuid4().hex, True).get, key)
    deny(Ledger(uuid4().hex, run, True).get, key)
    assert db.get(key)["call_id"] is None
    call = "call_" + key
    db.attach(key, call)
    deny(db.attach, key, "call_duplicate")
    assert connect().get(key)["call_id"] == call
    deny(db.settle, key, "call_other", 5, 12000)
    assert db.remaining() == 0
    db.settle(key, call, 6, 12000)
    connect().settle(key, call, 6, 12000)
    assert db.remaining() == 594
    deny(db.settle, key, call, 1, 12000)
    deny(db.settle, key, call, 6, 14000)
    assert connect().balance()==(594,1548000)
    deny(db.reserve, key, 600, {}, 238000)
    deny(db.reserve, uuid4().hex, 99, {}, 238000)
    for cost in (450, 62):
        another = uuid4().hex
        db.reserve(another, 600, {}, 238000)
        db.attach(another, "call_" + another)
        db.settle(another, "call_" + another, cost, 20000)
    assert db.remaining() == 82
    deny(connect().reserve, uuid4().hex, 600, {}, 238000)
    ws,run=uuid4().hex,uuid4().hex
    for _ in range(6):
        ticket=uuid4().hex
        connect().reserve(ticket,600,{},240000)
        connect().attach(ticket,"call_"+ticket)
        connect().settle(ticket,"call_"+ticket,44,240000)
    assert connect().balance()==(336,120000)
    deny(connect().reserve,uuid4().hex,600,{},240000)
    deny(connect().reserve,uuid4().hex,600,{},120001)
    ticket=uuid4().hex
    connect().reserve(ticket,100,{},120000)
    assert connect().balance()==(0,0)
    connect().attach(ticket,"call_"+ticket)
    deny(connect().settle,ticket,"call_"+ticket,None,120000)
    assert connect().pending()==ticket
    connect().settle(ticket,"call_"+ticket,22,120000)
    assert connect().balance()==(314,0)
    deny(connect().reserve,uuid4().hex,600,{},1)
    print("Stage passed: competition, crash hold, isolation, replay, restart, conflict, cumulative cap.")


async def integrated(case, folder):
    session = Session(workspace=str(uuid4()))
    session_id = "call_" + uuid4().hex
    metadata = {}
    created = []
    def reply(request):
        path = request.url.path
        if path.startswith("/get-agent/"):
            return httpx.Response(200, json=dict(agent_name=EMMA, agent_id="agent_fixture",
                version=0, is_published=False, voice_id="voice_id", language="en-US",
                response_engine=dict(type="retell-llm",llm_id="llm_id",version=0),
                data_storage_setting="everything", data_storage_retention_days=1,
                contact_memory_config=dict(enable_read=False,enable_update=False),
                guardrail_config=dict(input_topics=["platform_integrity_jailbreaking"],
                                      output_topics=["regulated_professional_advice","harassment","self_harm",
                                        "sexual_exploitation","violence","defense_and_national_security",
                                        "illicit_and_harmful_activity","gambling","child_safety_and_exploitation"]),
                opt_in_signed_url=True, max_call_duration_ms=238000))
        if path.startswith("/get-voice/"):
            return httpx.Response(200, json=dict(voice_name="Willa",voice_id="voice_id",provider="platform"))
        if path.startswith("/get-retell-llm/"):
            return httpx.Response(200, json=dict(llm_id="llm_id", version=0, general_prompt="{{persona}} {{company}} {{simulation}}",
                begin_message="test", general_tools=[dict(type="end_call")], model="tell-1"))
        if path == "/v3/create-web-call":
            assert json.loads(request.content)["agent_override"]["agent"]["max_call_duration_ms"]==238000
            created.append(path)
            metadata.update(json.loads(request.content)["metadata"])
            if case == "lost":
                raise httpx.ReadTimeout("mock")
            from tests.test_voice_join import gateway_response
            data = gateway_response(session_id)
            if case == "ice":
                data["ice_servers"][-1]["urls"] = "stun:untrusted.test"
            elif case == "expired":
                data["expires_at"] = int(time.time()*1000)-1
            elif case == "missing":
                del data["expires_at"]
            return httpx.Response(201, json=data)
        if path.startswith("/v2/get-call/"):
            return httpx.Response(200, json=dict(call_type="web_call", call_id=session_id, metadata=metadata,
                agent_id="agent_fixture", agent_version=0, call_status="ended", duration_ms=1500,
                call_cost={"combined_cost":3.01}, transcript_object=[dict(role="user",
                    content="Don't record me." if case == "withdrawn" else "Synthetic check")],
                recording_multi_channel_url="https://retellai.s3.us-west-2.amazonaws.com/mock.wav?sig=test"))
        assert path == "/mock.wav" and "authorization" not in request.headers
        return httpx.Response(200, content=b"mock contents only")

    transport = httpx.MockTransport(reply)
    creds = parse(b"agent_fixture\nmock-only", "f"*64)
    report = await inspect_agent(creds,transport)
    service = Studio(lambda:session.workspace, lambda:("Stored",report))
    service.adapter = HostedRetell(creds,report,transport=transport)
    service.reviewed, service.remaining = report.configuration, 600
    service.deadline = time.monotonic()+120
    service.ledger_factory = lambda ws,run: Ledger(ws,run,True)
    service.archive_factory = lambda *args: Archive(*args,folder=folder)
    ticket = service.review(session,Approval(scenario="lindenwerk-v2",revision=session.campaign.revision, persona="HR Manager", approved=True))
    key = ticket["review"]
    consent = Consent(review=key,hosted=True,recording=True,microphone=True)
    ledger = Ledger(session.workspace,session.campaign.run,True)
    failures = {"lost":"create_timeout","ice":"join_ice","expired":"expiry_elapsed","missing":"expiry_missing"}
    if case in failures:
        for attempt in range(2):
            try:
                await service.start(session,consent)
            except Problem as exc:
                if not attempt:
                    assert exc.status == 503 and exc.code == failures[case]
                    assert session_id not in exc.message and "untrusted.test" not in exc.message
                continue
            raise AssertionError("Unexpected successful start")
        assert created == ["/v3/create-web-call"] and ledger.pending() == key
        assert ledger.get(key)["call_id"] == (None if case == "lost" else session_id)
        archive = service.reviews[key].archive
        assert dpapi((archive.folder / (archive.code+".start.dpapi")).read_bytes()) == failures[case].encode()
        return
    await service.start(session, consent)
    assert ledger.pending() == key
    assert ledger.get(key)["call_id"] == session_id
    if case == "withdrawn":
        assert (await service.finish(session,key)) == {"withdrawn": True}
        assert ledger.balance() == (596,1558500)
        assert not service.reviews[key].archive.notes.exists()
        return
    assert (await service.finish(session,key))["recording_available"]
    assert ledger.balance() == (596,1558500)
    item = service.reviews[key]
    saved = item.archive.notes.read_bytes()
    assert b"Synthetic check" not in saved and b"Synthetic check" in dpapi(saved)
    assert b"sig=test" not in dpapi(saved)
    # No audio generation. A decoder double represents a two-channel input.
    with patch("app.voice.provider.wave.open") as decoder:
        audio = decoder.return_value.__enter__.return_value
        audio.getnframes.return_value = 12000
        audio.getnchannels.return_value = 2
        audio.getframerate.return_value = 8000
        audio.getsampwidth.return_value = 2
        audio.readframes.return_value = bytes(48000)
        with patch("httpx.Response.aiter_bytes", fake_chunks):
            sample = await service.adapter.download(item.result)
        item.archive.store_audio(sample)
        assert item.archive.read_audio() == sample
    item.archive.discard()
    assert not item.archive.notes.exists() and not item.archive.recording.exists()
    restarted = Archive(*item.owner[:2], key, folder=folder)
    deny(restarted.store_audio, sample)
    deny(restarted.save, {}, item.result)
    deny(restarted.checkpoint)


async def fake_chunks(self):
    yield b"fixture"*7000


if __name__ == "__main__":
    exercise()
    with tempfile.TemporaryDirectory() as testdir:
        for case in ("lost","ice","expired","missing","withdrawn","settled"):
            asyncio.run(integrated(case, Path(testdir)))
    print("Mocked network with staging ledger, lost response, encrypted transcript and media lifecycle passed.")
