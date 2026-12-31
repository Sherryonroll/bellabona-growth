"""Child services for the private demo. One pipe per service, no launch files."""
import json
import os
from pathlib import Path
import sys
import threading
import time
from uuid import uuid4

import uvicorn

from app import demo_paths
from app.core import ROOT, Settings

PORTS = {"review": 8778, "practice": 8770, "creative": 8869, "planner": 8787, "unified": 8787}


def permitted(mode, method, path):
    if method in {"GET", "HEAD"}:
        return True
    if method == "PUT":
        return path == "/api/v1/campaign"
    if method != "POST":
        return False
    if path == "/session":
        return True
    if mode == "review":
        return path == "/api/v1/intelligence/analyse"
    if mode == "practice":
        return path in {"/api/v1/crm/search", "/api/v1/outreach"} or path.startswith("/api/v1/booking/")
    return mode == "creative" and path.startswith("/api/v1/creative")


def prepare_art():
    from app.creative.catalog import PINNED, ART, digest, sources
    ART.mkdir(parents=True, exist_ok=True)
    if ART.resolve() != ART:
        raise RuntimeError("Redirected artwork directory")
    for name, fingerprint in PINNED.items():
        dest = ART / name
        if not dest.exists():
            data = (ROOT.parents[2] / "creative/full-assets" / name).read_bytes()
            if digest(data) != fingerprint:
                raise RuntimeError("Unrecognised artwork")
            with dest.open("xb") as f:
                f.write(data)
    sources()


def service(mode):
    demo_paths.enable()
    for key in list(os.environ):
        if key.startswith(("BB_", "RETELL_", "TAVILY_", "OLLAMA_", "CREATIVE_")):
            del os.environ[key]
    os.environ.update(BB_RESEARCH_STAGE="1", BB_STUDIO_STAGE="1",
                      BB_RECOVERY_STAGE="1" if mode == "review" else "0")
    from app.main import create_app
    from app.research import store
    from starlette.responses import JSONResponse
    from app.booking.routes import Booking
    from app.creative.store import Store
    from app.creative.worker import work, environment
    from app.outreach import portfolio
    from app import crm

    creative = booking = None
    local = ROOT.parent / "private"
    local.mkdir(exist_ok=True)
    if mode == "review":
        store.PRIVATE = demo_paths.resource("bb_s82_stage")
        with store.tx((store.PRIVATE / "operator").read_text().strip()) as db:
            db.execute("select 1 from runs limit 1")
    if mode == "practice":
        # Separate from every saved booking and from all research contacts.
        from tests.outreach_fixture import fixture
        store.PRIVATE = local / "rehearsal"
        store.PRIVATE.mkdir(exist_ok=True)
        if store.PRIVATE.resolve() != store.PRIVATE:
            raise RuntimeError("Invalid rehearsal directory")
        operator = store.PRIVATE / "operator"
        if not operator.exists():
            with operator.open("x") as f:
                f.write(str(uuid4()))
        portfolio.load = lambda session: fixture(session.workspace)
        booking = Booking(stage=True)
        crm.execute("select 1", ())
    if mode == "creative":
        prepare_art()
        from uuid import uuid5
        from app.creative.catalog import read_csv
        creative = Store(True)
        creative.workspace = uuid5(creative.workspace, "s9-private-rehearsal")
        creative.briefs = read_csv(ROOT.parents[2] / "bb_s8/briefs.csv")
        environment(creative)
        creative.recent()
    settings = Settings(GROWTH_PORT=PORTS[mode])
    app = create_app(settings, booking=booking, creative=creative)

    @app.middleware("http")
    async def restrict(request, call_next):
        if not permitted(mode, request.method, request.url.path):
            return JSONResponse({"error":{"message":"This action is unavailable during the rehearsal."}},403)
        return await call_next(request)

    access = app.state.access
    return app, access.launch if creative else access.pilot, (lambda stop: work(creative, stop)) if creative else None


def main(mode,emma=None,console=False):
    if mode == "unified":
        from tools.unified import build, configure
        if emma is None and not os.getenv("GROWTH_ISOLATED_TEST"):
            configure(True)
            try:
                from tools.inline_emma import Inline
                candidate = Inline()
                if candidate.workspace():
                    emma = candidate
            except (OSError, RuntimeError, ValueError):
                configure(False)
        app, launch, worker = build(emma)
    elif mode == "planner":
        from starlette.staticfiles import StaticFiles
        app, launch, worker = StaticFiles(directory=ROOT.parent / "planner", html=True), None, None
    else:
        app, launch, worker = service(mode)
    config = uvicorn.Config(app, host="127.0.0.1", port=PORTS[mode], proxy_headers=False,
                            access_log=False, log_level="critical", timeout_graceful_shutdown=6)
    sock = config.bind_socket()
    server = uvicorn.Server(config)

    stop = threading.Event()
    renderer = threading.Thread(target=worker, args=(stop,)) if worker else None

    def monitor():
        while not server.started:
            time.sleep(.05)
        if renderer:
            renderer.start()
            time.sleep(.8)
            if not renderer.is_alive():
                server.should_exit = True
                return
        payload=json.dumps({"origin": f"http://127.0.0.1:{PORTS[mode]}", "launch":launch})
        if console:
            payload=json.dumps({"origin": f"http://127.0.0.1:{PORTS[mode]}", "launch":launch,
                                "history":bool(emma and emma.archive_mode)})
        try:
            if console:
                import subprocess
                print("Close the Growth OS window to end this attended session.",flush=True)
                subprocess.run(["node","tools/attended.cjs"],input=payload.encode(),check=True)
            else:
                print(payload, flush=True)
                sys.stdin.readline()
        finally:
            server.should_exit = True
    threading.Thread(target=monitor, daemon=True).start()
    try:
        server.run(sockets=[sock])
    finally:
        stop.set()
        if renderer and renderer.is_alive():
            renderer.join()
        sock.close()


if __name__ == "__main__":
    main(sys.argv[1])

