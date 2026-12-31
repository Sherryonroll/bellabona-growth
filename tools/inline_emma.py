"""One browser permit, always bound to a single fresh role review."""
import asyncio
import time

from fastapi import Request
from pydantic import Field

from app.core import Problem
from app.voice.development import profile
from app.voice.ledger import RESERVE_CENTS, CEILING
from app.voice.provider import HostedRetell
from app.voice.studio import Studio, Approval, checks
from tools.attended import verify_profile


class Permit(Approval):
    prepaid: int = Field(ge=RESERVE_CENTS, le=1000)
    billing: bool
    authorize: bool


class Inline(Studio):
    inline = True

    def __init__(self):
        super().__init__(snapshot=self.local)
        self.archive_mode = True

    @staticmethod
    def local():
        try:
            return "Stored", profile()[1]
        except Exception:
            return "Unavailable", None

    def allowance(self, session):
        ledger = self.ledger_factory(*self.owner(session)[:2])
        return ledger.balance()

    def status(self, session):
        status = super().status(session)
        try:
            cents, duration = self.allowance(session)
            calendar = bool(self.calendar_source(self.owner(session)[:2]))
        except Exception:
            cents, duration, calendar = None, None, False
        return dict(status, inline=True, archive_mode=False, live_enabled=False,
                    development=True, calendar=calendar, available=cents, remaining_ms=duration,
                    possible=bool(not self.active and calendar and status["authenticated"]
                                  and cents >= RESERVE_CENTS and duration >= 238000))

    async def authorize(self, session, body):
        async with self.lock:
            self.owner(session)
            session.verify(body.revision)
            if self.active or not all((body.billing, body.authorize, body.approved)):
                raise Problem(409, "permit", "Finish any active attempt and confirm all checks.")
            self.deadline = 0
            self.reviews = {k:v for k,v in self.reviews.items() if v.consumed}
            try:
                report = await verify_profile(True)
                creds, pin = profile()
                cents, ms = self.allowance(session)
                if (checks(report) or report.configuration != pin.configuration
                        or report.credential != creds.fingerprint or not creds.development
                        or not self.calendar_source(self.owner(session)[:2])):
                    raise ValueError()
                if cents < RESERVE_CENTS or ms < report.duration_ms or session.expires-time.monotonic() < 360:
                    raise Problem(409, "budget", "Check existing holds, session time and internal allowance.")
                if self.hosted:
                    await self.adapter.transport.aclose()
                self.adapter = HostedRetell(creds, report)
            except Problem:
                raise
            except Exception:
                raise Problem(409, "profile", "Check the development fingerprint, connectivity, calendar and ledger. No call requested.") from None
            self.snapshot = lambda: ("Stored", report)
            self.development_pin = self.reviewed = report.configuration
            self.remaining, self.remaining_ms = min(cents, body.prepaid, CEILING), ms
            self.deadline, self.used = time.monotonic()+600, False
            return dict(super().review(session, body), permit_seconds=600)


def attach(app, studio):
    @app.post("/api/v1/voice/authorize")
    async def permit(request: Request, body: Permit):
        return await studio.authorize(request.state.session, body)

