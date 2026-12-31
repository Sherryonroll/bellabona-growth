import asyncio
from collections.abc import Awaitable, Callable
from time import perf_counter

from .campaign import Session
from .core import Problem
from .evidence import Analysis, Classification, prepare, verify
from .ollama import Ollama
from .gpu import priority


def disagreement(items,response):
    """Retry label/source alignment once. Never salvage unknown sources or invented numbers."""
    expected={i.source:i.observation for i in items}
    counts={None,*(v.count for v in expected.values())}
    if any(v.source not in expected or v.count not in counts for v in response.observations):
        raise Problem(502,"unsupported","An unsupported reference or count was rejected.")
    actual={v.source:v for v in response.observations}
    if len(actual)!=len(response.observations) or actual.keys()!=expected.keys():
        return set(expected)
    return {s for s,v in expected.items() if actual[s]!=v}


def checked_subset(items,response,uncertain):
    # A missing counterclaim could turn a conflict into an asserted fact. Withhold
    # every member of that family, not just the item the model failed to verify.
    kinds={i.observation.kind for i in items if i.source in uncertain}
    if "suspicious" in kinds:
        raise Problem(502,"unsupported","Check quarantined instructions.")
    if "other" in kinds:
        kinds.update({"local","hiring"})
    for group in ({"local","unknown"},{"canteen","absent","gap"},{"provider","satisfaction",
                   "dissatisfaction","complaint"},{"retain","switch"}):
        if kinds & group:
            kinds.update(group)
    withheld={i.source for i in items if i.observation.kind in kinds}
    accepted=[o for o in response.observations if o.source not in withheld]
    if not accepted:
        raise Problem(502,"unsupported","No classifications could be verified. Check the evidence.")
    return [i for i in items if i.source not in withheld],Classification(observations=accepted),withheld


class Intelligence:
    """One generation slot and at most one retry within the original timeout."""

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
                    calls=[]
                    pending=items
                    observed={}
                    for attempt in range(2):
                        if attempt and (await disconnected() or perf_counter()-start>34):
                            break
                        session.verify(campaign.revision)
                        model=await self.provider.infer(pending)
                        calls.append(model)
                        uncertain=disagreement(pending,model.response)
                        for obs in model.response.observations:
                            if obs.source not in uncertain:
                                observed[obs.source]=obs
                        if not uncertain:
                            break
                        # Only retry independent, disputed items. Adjacent clauses can
                        # otherwise induce the same label error on both passes.
                        pending=[i for i in pending if i.source in uncertain]
                    if not observed:
                        raise Problem(502,"unsupported","No labels could be verified. Check the original evidence.")
                    response=Classification(observations=[observed[i.source] for i in items if i.source in observed])
                    return calls,uncertain,response
            task = asyncio.create_task(interactive())
            try:
                async with asyncio.timeout(50):
                    while not task.done():
                        await asyncio.wait({task}, timeout=0.15)
                        if await disconnected():
                            raise Problem(499, "cancelled", "Analysis cancelled.")
                        session.verify(campaign.revision)
                    calls,uncertain,response = task.result()
            except TimeoutError:
                raise Problem(504, "timeout", "Analysis timed out. Try again.") from None
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

            session.verify(campaign.revision)
            check = perf_counter()
            if uncertain:
                accepted,response,withheld=checked_subset(items,response,uncertain)
                result=verify(accepted,response,campaign)
                result=result.model_copy(update={
                    "recommended_buyer_role":None,
                    "suggested_internal_action":"review_suspicious_input" if result.suspicious else "verify_evidence",
                    "unknown_fields":sorted(set(result.unknown_fields+["recommended_buyer_role"])),
                    "evidence_references":{k:v for k,v in result.evidence_references.items() if k!="recommended_buyer_role"},
                    "review_notes":result.review_notes+["Model disagreement. Withheld "+", ".join(
                        "E"+i.source.split("-")[-1] for i in items if i.source in withheld)+". Check the original input."]})
            else:
                result=verify(items,response,campaign)
            end = perf_counter()
            return {"revision": campaign.revision, "run": campaign.run, "persona": campaign.persona,
                    "submission": body.submission, "result": result, "validation": "passed",
                    "sources": {i.source: {"suspicious": "Instruction withheld", "other": "Unverified statement"}
                                .get(i.observation.kind, i.text) for i in items},
                    "timing": {"model":getattr(self.provider,"model","Test adapter"),"residency": calls[0].residency, "load_ms": sum(c.load_ms for c in calls),
                               "attempts": len(calls), "withheld": len(withheld) if uncertain else 0,
                               "generation_ms": sum(c.generation_ms for c in calls), "queue_ms": 0,
                               "validation_ms": round((end - check) * 1000, 3),
                               "total_ms": round((end - start) * 1000, 2)}}
