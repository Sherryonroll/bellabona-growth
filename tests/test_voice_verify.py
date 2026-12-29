import asyncio
import hashlib

import httpx
import pytest

from app.voice.vault import ciphertext, parse, VoiceError
from app.voice.verify import inspect_agent, EMMA
from app.voice import studio


def test_vault_rejects_missing_corrupt_or_malformed(tmp_path):
    with pytest.raises(VoiceError):
        ciphertext(tmp_path)
    (tmp_path / "credentials.dpapi").write_bytes(b"bad")
    with pytest.raises(VoiceError):
        ciphertext(tmp_path)
    for pair in (b"", b"\nsecret", b"agent\n", b"a\nb\nc", b"../id\nkey", b"id\nid", b"a\nb c"):
        with pytest.raises(VoiceError):
            parse(pair, "test")


def verify(handler):
    creds = parse(b"agent_synthetic\nsynthetic-only-key", "f" * 64)
    assert "synthetic" not in repr(creds)
    return asyncio.run(inspect_agent(creds, httpx.MockTransport(handler)))


def test_redacted_identity_and_version(caplog):
    calls = []

    def respond(request):
        calls.append(request.url.path)
        assert request.method == "GET"
        assert request.headers["authorization"] == "Bearer synthetic-only-key"
        body = {"agent_id": "agent_synthetic", "agent_name": EMMA, "version": 0, "is_published": False,
                "language": "en-US", "voice_id": "voice_mock", "webhook_url": "hidden",
                "response_engine": {"type": "retell-llm", "llm_id": "llm_mock", "version": 0}}
        if "get-voice" in request.url.path:
            body = {"voice_id": "voice_mock", "voice_name": "Kate", "provider": "retell"}
        if "get-retell-llm" in request.url.path:
            assert request.url.params["version"] == "0"
            body = {"llm_id": "llm_mock", "version": 0, "model": "tell-1", "general_prompt": "hidden"}
        return httpx.Response(200, json=body)

    caplog.set_level("DEBUG")
    report = verify(respond)
    assert report.version == 0 and not report.published and report.voice == "Kate"
    assert len(calls) == 3
    assert all(value not in report.model_dump_json() + caplog.text for value in
               ["agent_synthetic", "synthetic-only-key", "hidden", "llm_mock", "voice_mock"])


@pytest.mark.parametrize("code", [401, 403, 404, 429, 503, 302, 200, 0])
def test_failure_redacted(code):
    def respond(request):
        if not code:
            raise httpx.ReadTimeout("hidden")
        return httpx.Response(code, json={"agent_id": "agent_synthetic", "agent_name": "hidden"})
    with pytest.raises(VoiceError) as err:
        verify(respond)
    assert "hidden" not in str(err.value)
    if code not in (0, 200):
        assert str(code) in str(err.value)


def test_no_stale_success_after_key_change(tmp_path, monkeypatch):
    from tests.test_voice import fixture_report
    monkeypatch.setattr(studio, "VAULT", tmp_path)
    fixture = b"synthetic ciphertext only"
    (tmp_path / "credentials.dpapi").write_bytes(fixture)
    report = fixture_report(credential=hashlib.sha256(fixture).hexdigest())
    (tmp_path / "status.json").write_text(report.model_dump_json())
    assert studio.cached() == ("Stored", report)
    (tmp_path / "credentials.dpapi").write_bytes(fixture + b"changed")
    assert studio.cached() == ("Stored", None)
    (tmp_path / "status.json").write_bytes(b"bad")
    assert studio.cached() == ("Stored", None)
