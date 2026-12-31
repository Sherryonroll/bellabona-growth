"""Private authenticated API. No arbitrary data imports, upload, sender or destination."""
import asyncio
from collections import deque
from time import monotonic

from fastapi import APIRouter, Request, Response

from ..core import Problem
from . import portfolio, studio


def studio_router(client, source_loader=None):
    load = source_loader or portfolio.load
    router = APIRouter(prefix="/api/v1/outreach")
    slot = asyncio.Lock()
    attempts = deque()

    async def snapshot(session, company=None):
        revision = session.campaign.revision
        source = await asyncio.to_thread(load, session)
        result = await asyncio.to_thread(studio.read, source, session, company)
        session.verify(revision)
        return result

    @router.get("")
    async def dashboard(request: Request):
        return await snapshot(request.state.session)

    @router.get("/history")
    async def history(request: Request, company: str):
        return await snapshot(request.state.session, company)

    @router.post("")
    async def change(request: Request, body: studio.Command):
        if body.action == "generate":
            while attempts and attempts[0] < monotonic()-60:
                attempts.popleft()
            if slot.locked() or len(attempts) >= 24:
                raise Problem(429, "busy", "Generation busy. Resume missing sequences in a minute.")
            async with slot:
                attempts.append(monotonic())
                version = await studio.execute(request.state.session, body, client, load)
        else:
            version = await studio.execute(request.state.session, body, client, load)
        return dict(version=version, send_allowed=False)

    @router.get("/export")
    async def export(request: Request, revision: str, source: str):
        from .exports import package
        session = request.state.session
        session.verify(revision)
        data = await snapshot(session)
        studio.need(data["source"] == source)
        content = await asyncio.to_thread(package, data)
        session.verify(revision)
        return Response(content, media_type="application/zip", headers={
            "Content-Disposition": 'attachment; filename="Private_Outreach_Assessment.zip"'})

    return router
