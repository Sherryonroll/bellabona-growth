import asyncio
from collections.abc import Awaitable, Callable
from time import perf_counter

from .campaign import Session
from .core import Problem
from .evidence import Analysis, prepare, verify
from .ollama import Ollama
from .gpu import priority


class Intelligence:
    """One event loop, one generation slot, no waiting queue or auto-retries."""

    def __init__(self, provider: Ollama):
        self.provider = provider
        self.slot = asyncio.Lock()

    async def analyse(self, session: Session, body: Analysis, disconnected: Callable[[], Awaitable[bool]]) -> dict:
        start = perf_counter()
        session.verify(body.revision)
        if body.submission in session.seen:
            raise Problem(409, "duplicate", "Already submitted. Run a new analysis to try again.")
        if self.slot.locked():
            raise Problem(429, "busy", "Another analysis is running. Please retry when it finishes.")
        if len(session.seen) >= 200:
            raise Problem(429, "limit", "Session limit reached. Reopen the private launch file.")
        campaign = session.campaign
        items = prepare(body.text, campaign.city)
        session.seen.add(body.submission)
        async with self.slot:
            async def interactive():
                async with priority():
                    return await self.provider.infer(items)
            task = asyncio.create_task(interactive())
            try:
                async with asyncio.timeout(50):
                    while not task.done():
                        await asyncio.wait({task}, timeout=0.15)
                        if await disconnected():
                            raise Problem(499, "cancelled", "Analysis cancelled.")
                        session.verify(campaign.revision)
                    inference = task.result()
            except TimeoutError:
                raise Problem(504, "timeout", "Analysis timed out. Try again.") from None
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

            session.verify(campaign.revision)
            check = perf_counter()
            result = verify(items, inference.response, campaign)
            end = perf_counter()
            return {"revision": campaign.revision, "run": campaign.run, "persona": campaign.persona,
                    "submission": body.submission, "result": result, "validation": "passed",
                    "sources": {i.source: {"suspicious": "Instruction withheld", "other": "Unverified statement"}
                                .get(i.observation.kind, i.text) for i in items},
                    "timing": {"residency": inference.residency, "load_ms": inference.load_ms,
                               "generation_ms": inference.generation_ms, "queue_ms": 0,
                               "validation_ms": round((end - check) * 1000, 3),
                               "total_ms": round((end - start) * 1000, 2)}}
