"""Loopback, private launch proof, bounded in-memory sessions and CSRF."""
import asyncio
import secrets
from time import monotonic
from uuid import uuid4

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .campaign import Session
from .core import Problem, Settings


def failure(request: Request, problem: Problem) -> JSONResponse:
    return JSONResponse({"error": {"code": problem.code, "message": problem.message},
                         "request_id": request.state.rid}, status_code=problem.status)


class Access:
    def __init__(self) -> None:
        self.launch = secrets.token_urlsafe(32)
        self.pilot = secrets.token_urlsafe(32)
        self.sessions: dict[str, Session] = {}
        self.booking = None
        self.creative_workspace = None

    def sign_in(self, token: str) -> Response:
        pilot = secrets.compare_digest(token.encode(), self.pilot.encode())
        if not pilot and not secrets.compare_digest(token.encode(), self.launch.encode()):
            raise Problem(403, "login", "Reopen the current private launch file.")
        self.sessions = {key: value for key, value in self.sessions.items() if value.expires > monotonic()}
        if len(self.sessions) >= 32:
            raise Problem(429, "sessions", "Too many sessions. Restart the local server.")
        key = secrets.token_urlsafe(32)
        self.sessions[key] = Session()
        if pilot:
            from .research.store import PRIVATE
            self.sessions[key].workspace = (PRIVATE / "operator").read_text().strip()
            if self.booking:
                self.booking.bind(self.sessions[key])
        # A same-origin navigation after the file POST allows a Strict cookie.
        response = Response('<!doctype html><meta http-equiv="refresh" content="0;url=/">'
                            '<a href="/">Open dashboard</a>', media_type="text/html")
        if self.creative_workspace and not pilot:
            self.sessions[key].workspace = self.creative_workspace
            response = Response('<!doctype html><meta http-equiv="refresh" content="0;url=/creative">'
                                '<a href="/creative">Open Creative Studio</a>', media_type="text/html")
        response.set_cookie("growth_session", key, max_age=3600, httponly=True, samesite="strict")
        return response

    def session_for(self, request: Request):
        return self.sessions.get(request.cookies.get("growth_session", ""))

    def authenticate(self, request: Request, origin: str) -> None:
        session = self.session_for(request)
        if not session or session.expires <= monotonic():
            raise Problem(401, "session", "Open private/open.html to start a local session.")
        if request.headers.get("sec-fetch-site", "same-origin") not in {"none", "same-origin"}:
            raise Problem(403, "origin", "Use the local dashboard.")
        if request.method not in {"GET", "HEAD"}:
            if (request.headers.get("origin") != origin or
                    not secrets.compare_digest(request.headers.get("x-csrf-token", "").encode(), session.csrf.encode())):
                raise Problem(403, "origin", "Reload the local dashboard and try again.")
            if request.headers.get("content-type", "").split(";")[0] != "application/json":
                raise Problem(415, "media", "Send JSON.")
        request.state.session = session


class Boundary:
    def __init__(self, app: ASGIApp, settings: Settings, access: Access, voice=None):
        self.voice = voice
        self.app, self.settings, self.access = app, settings, access

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        request.state.rid = uuid4().hex
        started = False

        async def secured(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                gateway = b""
                permissions = b"microphone=(), camera=()" if scope["path"] == "/voice" else b"microphone=(self), camera=()"
                if getattr(self.access, "unified", False):
                    permissions = b"microphone=(), camera=()"
                    if scope["path"] == "/planner/":
                        gateway = b" http://127.0.0.1:54321/functions/v1/intake"
                if (scope["path"] == "/voice" and self.voice and (getattr(self.voice, "inline", False)
                        or self.voice.hosted and not self.voice.adapter.mocked) and message["status"] == 200
                        and request.state.session.workspace == self.voice.workspace()):
                    if not getattr(self.access,"unified",False) or getattr(request.state,"talk",False):
                        gateway = b" https://api.retellai.com/webrtc-proxy/"
                        permissions = b"microphone=(self), camera=()"
                message["headers"].extend([
                    (b"x-request-id", request.state.rid.encode()), (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"no-referrer"),
                    (b"permissions-policy", permissions),
                    (b"content-security-policy", b"default-src 'self'; base-uri 'none'; frame-ancestors 'none'; "
                     b"object-src 'none'; form-action 'self'; media-src blob:; connect-src 'self'" + gateway),
                ])
            await send(message)

        try:
            if (not request.client or request.client.host != "127.0.0.1" or
                    request.headers.get("host") != self.settings.origin[7:]):
                raise Problem(403, "local", "Loopback only.")
            path = scope["path"]
            if path != "/session" and not path.startswith("/static/"):
                self.access.authenticate(request, self.settings.origin)
            buffer = bytearray()
            async with asyncio.timeout(5):
                async for part in request.stream():
                    if len(buffer) + len(part) > 8192:
                        raise Problem(413, "size", "Request too large. Shorten the input.")
                    buffer.extend(part)
            sent = False

            async def replay() -> Message:
                nonlocal sent
                if sent:
                    return await receive()
                sent = True
                return {"type": "http.request", "body": bytes(buffer), "more_body": False}

            return await self.app(scope, replay, secured)
        except Problem as exc:
            if exc.status == 401 and getattr(self.access,"unified",False):
                if request.method=="GET" and request.headers.get("sec-fetch-dest")=="document":
                    response=Response("""<!doctype html><meta charset="utf-8"><title>Session ended</title>
                    <main><h1>Your private session has ended</h1><p>Close this window and restart Growth OS
                    from PowerShell in the project folder. Saved work remains available after sign-in.</p>
                    <pre>&amp; .\\private\\S9\\Development\\Start-GrowthOS.ps1</pre></main>""",status_code=401,media_type="text/html")
                else:
                    response=failure(request,Problem(401,"session","Session expired. Close this window and restart Growth OS in PowerShell."))
            else:
                response = failure(request, exc)
        except TimeoutError:
            response = failure(request, Problem(408, "read", "Request timed out. Try again."))
        except Exception:
            # Raw framework exceptions may contain private request data.
            response = failure(request, Problem(500, "internal", "Local error. Reload and retry."))
        if not started:
            await response(scope, receive, secured)
