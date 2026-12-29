"""Disposable synthetic session. Run with python -m tests.voice_browser."""
import json
from pathlib import Path
import secrets
import socket
import subprocess
import threading
import time

import httpx
import uvicorn

from app.campaign import Session
from app.core import Settings
from app.main import create_app
from app.voice.studio import Studio
from app.voice.provider import Retell
from app.voice.vault import parse
from .test_voice import WORKSPACE, fixture_report


def exercise(mock_call=False):
    report = fixture_report(memory=True, retention_days=None, duration_ms=259000, signed_urls=True,
                            input_guards=1, output_guards=9)
    calls = []
    meta = {}

    def respond(request):
        calls.append(request.url.path)
        if request.method == "POST":
            meta.update(json.loads(request.content)["metadata"])
            return httpx.Response(201, json=dict(call_id="call_fixture", access_token="synthetic_join",
                ice_servers=[], transport="gateway", expires_at=int(time.time()*1000)+30000))
        return httpx.Response(200, json=dict(call_id="call_fixture", metadata=meta, call_status="ended", call_type="web_call",
            agent_id="agent_fixture", agent_version=0, duration_ms=5000, call_cost={"combined_cost":1},
            transcript_object=[{"role":"agent","content":"Synthetic test."},
                               {"role":"user","content":"Please stop."}]))

    studio = Studio(lambda: WORKSPACE, lambda: ("Stored", report))
    if mock_call:
        report = fixture_report()
        studio.adapter = Retell(parse(b"agent_fixture\nsynthetic_key", report.credential), httpx.MockTransport(respond))
        studio.remaining, studio.reviewed = 600, report.configuration
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        settings = Settings(GROWTH_PORT=sock.getsockname()[1])
        app = create_app(settings, voice=studio)
        token = secrets.token_hex(24)
        app.state.access.sessions[token] = Session(workspace=WORKSPACE)
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning", proxy_headers=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            if not mock_call:
                subprocess.run(["node", str(Path(__file__).with_name("dashboard_rail.cjs"))], check=True,
                               timeout=90, text=True, input=json.dumps(dict(origin=settings.origin, token=token)))
            subprocess.run(["node", str(Path(__file__).with_suffix(".cjs"))], check=True, timeout=70,
                           text=True, input=json.dumps(dict(origin=settings.origin, token=token, mock=mock_call)))
            assert calls == (["/v3/create-web-call", "/v2/get-call/call_fixture"] if mock_call else [])
        finally:
            server.should_exit = True
            thread.join(5)


if __name__ == "__main__":
    exercise()
    exercise(True)
