"""Separate, attended, read-only S7.2 playback. Never part of the demo startup."""
import os
import secrets
import sys
import time
from pathlib import Path

import uvicorn
from starlette.responses import Response


def allowed(method, path):
    return ((method == "GET" and (path.startswith("/static/") or path in {
        "/voice", "/api/v1/voice", "/crm"})) or
        (method == "POST" and path in {
            "/session", "/api/v1/voice/saved", "/api/v1/voice/recording",
            "/api/v1/booking/search", "/api/v1/booking/status"}))


def prepare():
    from app import demo_paths
    demo_paths.enable(saved=True)
    for k in list(os.environ):
        if k.startswith(("BB_", "RETELL_", "TAVILY_")):
            del os.environ[k]
    os.environ["PGOPTIONS"] = "-c default_transaction_read_only=on"
    # Resolve the original vault before importing the archive or any studio.
    from app.voice import vault
    vault.VAULT = demo_paths.resource("retell")
    from app.research import store
    store.PRIVATE = demo_paths.resource("bb_s3")
    from app.voice.live import saved_studio
    from app.booking.routes import Booking
    from app.main import create_app
    from app.core import Settings
    # The existing picker checks the operator, active consent, ledger, scope
    # and settled duration. No live adapter or amendment requests are admitted.
    studio = saved_studio(amend=True)
    studio.snapshot = lambda: (False, None)
    if studio.adapter or studio.saved_grant[2].persona != "Finance Manager":
        raise RuntimeError("Select the Finance Manager assessment.")
    studio.saved_grant[2].recording_available = studio.saved_grant[1].recording.is_file()
    booking = Booking(practice=False, amendments=True)
    archive = studio.saved_grant[1]
    from app.booking.storage import Store, digest
    from app.core import Problem

    class SingleCase(Store):
        def search(self, scope, term, status, page, upcoming=False):
            archive.require_consent()
            with self.connect(scope) as db:
                row = db.execute("select id from cases where source=%s", (digest(archive.scope),)).fetchone()
            if not row:
                raise Problem(404, "missing", "Case unavailable.")
            result = super().search(scope, term, status, page, upcoming)
            return dict(items=[r for r in result["items"] if r["id"] == row["id"]], more=False, limited=False)

        def get(self, scope, uid, key=None, owner=None):
            archive.require_consent()
            with self.connect(scope) as db:
                if not db.execute("select 1 from cases where id=%s and source=%s",
                                  (uid, digest(archive.scope))).fetchone():
                    raise Problem(404, "missing", "Case unavailable.")
            return super().get(scope, uid, key, owner)

    booking.store = SingleCase(booking.store.calendar, read_only=True)
    app = create_app(Settings(GROWTH_PORT=8769), voice=studio, booking=booking)

    @app.middleware("http")
    async def guard(request, call_next):
        path = request.url.path
        if path == "/" and request.method == "GET":
            return Response(status_code=303, headers={"Location":"/voice"})
        if not allowed(request.method, path):
            return Response(status_code=403)
        if path.startswith("/api/v1/booking/") or path == "/crm":
            session = app.state.access.sessions.get(request.cookies.get("growth_session", ""))
            if not session or not any(r.owner == (session.workspace, session.campaign.run, session.csrf)
                                      and r.expires > time.monotonic() and not r.withdrawn
                                      for r in studio.reviews.values()):
                return Response(status_code=403)
        res = await call_next(request)
        res.headers["Permissions-Policy"] = "microphone=(), camera=()"
        return res
    return app


def main():
    if len(sys.argv) != 1 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("Use an attended PowerShell terminal.")
    app = prepare()
    config = uvicorn.Config(app, host="127.0.0.1", port=8769, proxy_headers=False,
                            access_log=False, log_level="critical")
    sock = config.bind_socket()
    directory = Path(__file__).resolve().parents[1] / "private"
    directory.mkdir(exist_ok=True)
    file = directory / ("playback-" + secrets.token_hex(5) + ".html")
    try:
        with file.open("x", encoding="utf-8") as f:
            f.write('<meta name="referrer" content="no-referrer">'
                    '<form action="http://127.0.0.1:8769/session" method="post">'
                    f'<input type="hidden" name="launch" value="{app.state.access.pilot}"></form>'
                    '<script>document.forms[0].submit()</script>')
        print("Open this private file once in an isolated profile:", file)
        uvicorn.Server(config).run(sockets=[sock])
    finally:
        file.unlink(missing_ok=True)
        sock.close()


if __name__ == "__main__":
    main()

