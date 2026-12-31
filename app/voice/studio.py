"""Session-bound approval. The normal application has no provider or live permit."""
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import logging
import math
import re
import secrets
import time
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import Response

from ..core import Problem, ROOT
from .archive import Archive, write_private
from .evidence import identify, Evidence, withdrawn, stop_reason
from .review import commercial
from .ledger import Ledger, RESERVE_CENTS, LIMIT_MS
from .monitor import Transcript
from .provider import MAX_MS, Result, VoiceProvider, HostedRetell, Persona, SCENARIO, variables
from .vault import VAULT, ciphertext, VoiceError
from .verify import Report




def start_failure(reason):
    # Never surface provider bodies, validation inputs, IDs or transport exceptions.
    codes = {
        "join_ice":"The provider returned an unapproved ICE server.",
        "join_id":"The provider returned an invalid call identifier.",
        "join_transport":"The gateway transport was not recognized.",
        "join_token":"The temporary join token was missing or invalid.",
        "expiry_missing":"The creation response omitted the join expiry.",
        "expiry_malformed":"The creation response contained a non-integer expiry.",
        "expiry_units":"The creation response did not contain Unix milliseconds.",
        "expiry_elapsed":"The credential expired before browser handoff.",
        "create_timeout":"Retell call creation timed out.",
        "create_unavailable":"Retell call creation could not be confirmed.",
        "create_response":"The call creation response could not be validated.",
        "attach_failed":"The local ledger could not save the provider call reference.",
    }
    code = {"timeout":"create_timeout", "unavailable":"create_unavailable"}.get(reason, reason)
    if re.fullmatch(r"http_[1-5][0-9]{2}", code):
        message = "Retell call creation returned HTTP " + code[-3:] + "."
        code = "create_" + code
    else:
        if code not in codes:
            code = "create_response"
        message = codes[code]
    logging.getLogger(__name__).warning("Voice Studio start stopped (%s)", code)
    return Problem(503, code, message + " Check the existing reservation before any new attempt.")


def operator():
    from ..research.store import PRIVATE
    from .. import demo_paths
    if demo_paths.ATTENDED:
        PRIVATE=demo_paths.resource("bb_s3")
    try:
        return str(UUID((PRIVATE / "operator").read_text().strip()))
    except (OSError, ValueError):
        return None


def cached():
    try:
        fingerprint = hashlib.sha256(ciphertext(VAULT)).hexdigest()
    except (VoiceError, OSError):
        return "Unavailable", None
    try:
        path = VAULT / "status.json"
        if path.is_symlink() or path.stat().st_size > 8192:
            return "Stored", None
        report = Report.model_validate_json(path.read_bytes())
        if report.credential == fingerprint:
            return "Stored", report
    except (ValueError, OSError):
        pass
    return "Stored", None


def checks(r):
    issues = []
    if not r:
        return ["Verify the stored credentials and Emma’s agent identity."]
    if not 0 <= time.time() - r.checked < 86400:
        issues.append("Refresh the metadata check before approval.")
    if r.version != 0 or r.published or r.engine_version != 0:
        issues.append("Review Emma draft v0 and response engine v0 before launch.")
    if (r.detail_errors or (r.language, r.engine, r.model, r.voice, r.provider)
            != ("en-US", "retell-llm", "tell-1", "Willa", "platform")
            or not r.has_welcome or not r.has_prompt or not r.end_call_tool):
        issues.append("Review the voice, language and response engine.")
    if type(r.duration_ms) is not int or not 0 < r.duration_ms <= MAX_MS:
        issues.append("Set a positive call duration of at most four minutes.")
    if not r.scenario_inputs:
        issues.append("Verify all three Emma V2 scenario variables.")
    if r.extra_charges:
        issues.append("Review additional provider charges before reserving credit.")
    if r.storage != "everything" or r.retention_days != 1:
        issues.append("Keep both channels for one day and enable automatic deletion.")
    if not r.signed_urls:
        issues.append("Enable signed recording URLs.")
    if not r.jailbreak_filter or not r.advice_filter or r.input_guards < 1 or r.output_guards < 9:
        issues.append("Review input and output safeguards.")
    if r.memory or r.reads_memory or r.updates_memory or not r.memory_reported:
        issues.append("Disable both reading and updating contact memory.")
    if r.webhook or r.external_tools is not False:
        issues.append("Remove agent webhooks and external actions.")
    return issues


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Approval(Strict):
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    persona: Persona
    approved: bool
    scenario: Literal["lindenwerk-v2"]


class SavedAccess(Strict):
    code: str = Field(pattern=r"^[a-f0-9]{24}$")


class Receipt(Strict):
    review: str = Field(pattern=r"^[a-f0-9]{32}$")


class Withdrawal(Receipt):
    confirmation: Literal["withdraw-and-delete","spoken"]


class Finish(Receipt):
    refused: bool = False


class Consent(Receipt):
    microphone: bool
    hosted: bool
    recording: bool


class Outcome(Strict):
    schema_version: Literal["build2.voice.outcome.v2"] = "build2.voice.outcome.v2"
    workspace: str
    campaign: str
    call_id: str
    scenario: Literal["lindenwerk-v2"] = SCENARIO
    origin: Literal["synthetic","live"]
    commercial: dict
    persona: Persona
    simulation: Literal[True] = True
    consent: Consent
    agent_version: int
    duration_ms: int
    provider: Literal["Retell AI"] = "Retell AI"
    started_ms: int | None = None
    ended_ms: int | None = None
    extraction_fields: int = 0
    evidence: Evidence
    review_flags: list[str] = Field(default_factory=list)
    estimated_cents: float
    timezone: Literal["Europe/Berlin"] = "Europe/Berlin"
    cost_cents: float | None
    recording_available: bool
    qualified: Literal[False] = False
    booking: Literal["none"] = "none"
    review_state: Literal["requires_human_review"] = "requires_human_review"
    next_step: Literal["Review the simulated exchange"] = "Review the simulated exchange"


@dataclass
class Review:
    owner: tuple
    revision: str
    persona: str
    report: Report | None
    expires: float
    consumed: bool = False
    call_id: str | None = None
    consent: Consent | None = None
    result: Result | None = None
    outcome: Outcome | None = None
    ledger: Ledger | None = None
    archive: Archive | None = None
    withdrawn: bool = False
    monitor: Transcript | None = None
    scenario: str = SCENARIO
    refusal: bool = False
    resumed: bool = False
    processing: bool = False
    cue_key: str = ""
    cue: str = ""

    def presentation(self):
        view=self.outcome.model_dump(exclude={"workspace","campaign","consent","call_id"})
        if self.result.recording:
            view["recording_available"]=True
        if self.resumed:
            self.archive.require_consent()
            view["recording_available"]=self.archive.recording.is_file() and not self.archive.recording.is_symlink()
        return dict(**view,transcript=self.result.turns)

    def discard(self,reason="withdrawal"):
        self.withdrawn = True
        if self.monitor:
            self.monitor.close()
            self.monitor = None
        self.result = self.outcome = None
        if self.archive:
            self.archive.discard(reason)


class Studio:
    def __init__(self, workspace=operator, snapshot=cached):
        self.workspace, self.snapshot = workspace, snapshot
        self.reviews = {}
        self.saved_grant = None
        self.lock = asyncio.Lock()
        # A separate, explicitly authorized local launcher may grant ONE attempt.
        self.adapter: VoiceProvider | None = None
        self.reviewed = None
        self.remaining = 0
        self.remaining_ms = LIMIT_MS
        self.active = None
        self.deadline = 0
        self.used = False
        self.archive_mode = False
        self.results_access = False
        self.calendar_source = None
        self.development_pin = None
        self.ledger_factory = Ledger
        self.archive_factory = Archive

    @property
    def hosted(self):
        return isinstance(self.adapter, HostedRetell)

    @property
    def origin(self):
        if self.hosted and not self.adapter.mocked:
            return "live"
        return "synthetic" if self.adapter else "locked"

    def owner(self, session):
        if not session.workspace or session.workspace != self.workspace():
            raise Problem(403, "operator", "Open the saved workspace using the private research launcher.")
        return (session.workspace, session.campaign.run, session.csrf)

    def claim_saved(self, session, code):
        owner = self.owner(session)
        grant = self.saved_grant
        if not grant or self.adapter or time.monotonic() >= self.deadline or not secrets.compare_digest(grant[0],code):
            raise Problem(403, "saved", "Saved review unavailable. Check the console code.")
        _, archive, outcome, result = grant
        if archive.scope["workspace"] != owner[0] or outcome.workspace != owner[0]:
            raise Problem(403, "scope", "Review unavailable.")
        archive.require_consent()
        token = secrets.token_hex(16)
        self.reviews[token] = Review(owner, session.campaign.revision, outcome.persona, None,
            session.expires, consumed=True, call_id=outcome.call_id, archive=archive,
            outcome=outcome, result=result, consent=outcome.consent)
        self.saved_grant = None
        return {"review":token}

    def status(self, session):
        owner = self.owner(session)
        resume = next((token for token, item in reversed(self.reviews.items())
                       if item.owner == owner and item.revision == session.campaign.revision
                       and item.expires > time.monotonic() and not item.withdrawn
                       and item.outcome and item.outcome.origin == "live" and item.result
                       and item.result.duration_ms > 0 and {t.role for t in item.result.turns} == {"user","agent"}),None)
        stored, r = self.snapshot()
        return dict(origin=self.origin, scenario=SCENARIO, reserve=RESERVE_CENTS, remaining_ms=self.remaining_ms if self.hosted else None,
                    development=bool(self.development_pin and self.calendar_source),
                    archive_mode=self.archive_mode, permit_seconds=max(0,int(self.deadline-time.monotonic())) if self.hosted else 0,
                    credentials=stored, authenticated=bool(r), version=r.version if r else None,
                    checked=datetime.fromtimestamp(r.checked, timezone.utc).strftime("%d %b %Y, %H:%M UTC") if r else None,
                    published=r.published if r else None, details=bool(r and not r.detail_errors),
                    voice=r.voice if r else "Unknown", language=r.language if r else "Unknown",
                    model=r.model if r else "Unknown", duration=r.duration_ms if r else None,
                    retention=r.retention_days if r else None, signed=r.signed_urls if r else None,
                    memory=r.memory if r and r.memory_reported else None,
                    guards=[r.input_guards,r.output_guards] if r else None,
                    extraction=r.extraction_fields if r else None,
                    available=self.remaining if self.hosted else None,
                    issues=checks(r), live_enabled=self.enabled(r), live_verified=bool(resume), resume=resume,
                    saved_available=bool(self.saved_grant and time.monotonic()<self.deadline),
                    connection="Disconnected")

    def enabled(self, report):
        return bool(self.adapter and not self.active and not checks(report) and not self.used
                    and (not self.hosted or time.monotonic() < self.deadline)
                    and report.duration_ms <= self.remaining_ms and report.configuration == self.reviewed and RESERVE_CENTS <= self.remaining <= 600)

    def review(self, session, body):
        owner = self.owner(session)
        session.verify(body.revision)
        _, r = self.snapshot()
        if not body.approved or not r or body.scenario != SCENARIO:
            raise Problem(403, "review", "Review the fictional scenario and verified metadata first.")
        now = time.monotonic()
        self.reviews = {k:v for k,v in self.reviews.items()
                        if v.expires > now and (v.consumed or v.owner != owner)}
        token = secrets.token_hex(16)
        self.reviews[token] = Review(owner, body.revision, body.persona, r, min(now + 600, session.expires))
        return {"review":token, "live_enabled":self.enabled(r), "scenario":SCENARIO, "variables":variables(body.persona)}

    def find(self, session, token):
        owner = self.owner(session)
        item = self.reviews.get(token)
        if not item or item.scenario != SCENARIO or item.owner != owner or item.expires <= time.monotonic():
            raise Problem(403, "scope", "Review expired or unavailable in this session.")
        session.verify(item.revision)
        return item

    async def start(self, session, body):
        async with self.lock:
            item = self.find(session, body.review)
            if not all((body.hosted, body.recording, body.microphone, self.adapter, self.reviewed)):
                raise Problem(403, "disabled", "Live testing is disabled. Separate authorization is required.")
            _, report = self.snapshot()
            if (self.active or item.consumed or item.withdrawn or checks(report) or report != item.report
                    or report.configuration != self.reviewed):
                raise Problem(409, "review", "Session already used or configuration needs review.")
            if report.duration_ms > self.remaining_ms or not RESERVE_CENTS <= self.remaining <= 600:
                raise Problem(429, "quota", "Insufficient verified credit reserve.")
            if self.hosted:
                if self.used or time.monotonic() >= self.deadline or session.expires-time.monotonic() < 360:
                    raise Problem(403, "permit", "Approval unavailable or expiring. Restart the authorized session.")
                stage = "recheck"
                try:
                    await self.adapter.recheck()
                    self.find(session, body.review)
                    if time.monotonic() >= self.deadline:
                        raise VoiceError("expired")
                    if self.adapter.creds.development:
                        from .history import calendar_approved
                        if not calendar_approved(self) or not self.calendar_source:
                            raise VoiceError("calendar_unavailable")
                        self.adapter.calendar_snapshot=await asyncio.to_thread(self.calendar_source,item.owner[:2])
                        if not self.adapter.calendar_snapshot:
                            raise VoiceError("calendar_unavailable")
                        self.find(session,body.review)
                        if time.monotonic()>=self.deadline:
                            raise VoiceError("expired")
                    stage = "storage"
                    item.ledger = self.ledger_factory(*item.owner[:2])
                    item.archive = self.archive_factory(*item.owner[:2], body.review)
                    await asyncio.to_thread(item.archive.checkpoint)
                    stage = "reservation"
                    await asyncio.to_thread(item.ledger.reserve, body.review, self.remaining, {
                        "scenario":SCENARIO, "variables":variables(item.persona), "origin":self.origin,
                        "persona":item.persona, "simulation":True,
                        "configuration":report.configuration, "credential":report.credential,
                        "profile":"development94" if self.adapter.creds.development else "original",
                        "version":report.version, "approved":True,
                        "consent":body.model_dump(exclude={"review"})}, report.duration_ms)
                    self.used = True
                    self.find(session, body.review)
                except (VoiceError, OSError):
                    raise Problem(409, stage, {"recheck":"Emma configuration recheck failed.",
                        "storage":"Private storage checkpoint failed.",
                        "reservation":"Budget reservation failed. Check existing holds."}[stage]) from None
            item.consumed, item.consent = True, body
            item.expires = session.expires
            self.active = body.review
            self.remaining -= RESERVE_CENTS
            self.remaining_ms -= report.duration_ms
            failure = None
            try:
                join = await self.adapter.create(report, item.persona, body.review)
                call_id = join.call_id
            except VoiceError as exc:
                # A created call can have unusable ICE or token data. Preserve its ID for recovery only.
                call_id = self.adapter.created_id if self.hosted else None
                failure = start_failure(str(exc))
            if item.ledger and call_id:
                try:
                    await asyncio.to_thread(item.ledger.attach, body.review, call_id)
                except VoiceError:
                    failure = start_failure("attach_failed")
            server_time_ms = int(time.time()*1000)
            if not failure:
                try:
                    join.check_expiry(server_time_ms)
                except VoiceError as exc:
                    failure = start_failure(str(exc))
            if failure:
                if item.archive:
                    try:
                        await asyncio.to_thread(write_private, item.archive.folder / (item.archive.code + ".start.dpapi"),
                                                failure.code.encode("ascii"))
                    except (OSError, VoiceError):
                        logging.getLogger(__name__).warning("Voice Studio diagnostic storage unavailable")
                raise failure from None
            item.call_id = join.call_id
            self.find(session, body.review)
            return {**join.model_dump(exclude_none=True), "server_time_ms":server_time_ms,
                    "duration_ms":report.duration_ms, "origin":self.origin}

    async def finish(self, session, token, refused=False):
        async with self.lock:
            item = self.find(session, token)
            if item.report is None and item.archive and item.outcome and not item.withdrawn:
                item.archive.require_consent()
                return item.presentation()
            if not self.adapter or not item.call_id or item.withdrawn:
                raise Problem(409, "missing", "No call is associated with this review.")
            item.processing=True
            item.refusal |= refused
            if item.monitor and item.monitor.stop == "withdraw":
                item.discard("spoken_caption")
                return {"withdrawn": True}
            if item.monitor:
                item.refusal |= item.monitor.stop == "refuse"
                item.monitor.close()
            if item.refusal and isinstance(item.archive,Archive):
                item.archive.stop_followup()
            if not item.outcome or not item.result.recording or not item.result.turns:
                try:
                    result = await self.adapter.result(item.report, item.call_id)
                except VoiceError:
                    raise Problem(503, "pending", "Call results unavailable. Check this session again.") from None
                self.find(session, token)
                if item.withdrawn:
                    raise Problem(409, "withdrawn", "Consent was withdrawn.")
                if result.unjoined:
                    if item.ledger:
                        await asyncio.to_thread(item.ledger.settle, token, item.call_id, 0, 0)
                    return {"unjoined":True}
                if withdrawn(result.turns):
                    item.discard("spoken_result")
                    if item.ledger and result.cents is not None:
                        await asyncio.to_thread(item.ledger.settle, token, item.call_id, math.ceil(result.cents), result.duration_ms)
                    return {"withdrawn": True}
                if isinstance(item.archive,Archive) and not item.archive.notes.exists():
                    await asyncio.to_thread(item.archive.checkpoint_result,result,item.refusal)
                if result.cents is None:
                    raise Problem(503, "cost", "Cost pending. Credit reservation retained.")
                flags = []
                if result.duration_ms > item.report.duration_ms:
                    flags.append("Duration exceeded the configured ceiling.")
                if result.cents > RESERVE_CENTS:
                    flags.append("Charge exceeded the reserved estimate.")
                if {turn.role for turn in result.turns} != {"user","agent"}:
                    flags.append("Both speakers have not been verified.")
                facts = identify(result.turns)
                if item.refusal and not facts.refused:
                    # An earlier live refusal can disappear from a revised transcript.
                    # Do not keep qualifying or infer consent from later text.
                    facts = Evidence(stopped=True)
                    flags.append("Live refusal. Final transcript needs manual review.")
                outcome = Outcome(origin=self.origin, commercial=commercial(facts), workspace=item.owner[0], campaign=item.owner[1], call_id=item.call_id,
                    persona=item.persona, consent=item.consent, agent_version=item.report.version,
                    estimated_cents=round(result.duration_ms * 11 / 60000, 3), evidence=facts,
                    started_ms=result.started, ended_ms=result.ended, extraction_fields=result.extracted,
                    review_flags=flags,
                    duration_ms=result.duration_ms, cost_cents=result.cents, recording_available=bool(result.recording))
                if item.ledger:
                    try:
                        preserve=False
                        if isinstance(item.archive,Archive) and item.archive.notes.exists():
                            saved=item.archive.read(item.archive.notes)
                            old=saved["result"]
                            if (old.get("turns") and old["turns"]!=result.model_dump()["turns"]
                                    or old.get("cents")!=result.cents or old.get("duration_ms")!=result.duration_ms):
                                raise VoiceError("result_changed")
                            if old.get("turns"):
                                outcome=Outcome.model_validate(saved["outcome"])
                                preserve=True
                        if not preserve:
                            await asyncio.to_thread(item.archive.save, outcome.model_dump(), result)
                        await asyncio.to_thread(item.ledger.settle, token, item.call_id, math.ceil(result.cents), result.duration_ms)
                        if isinstance(item.archive,Archive):
                            item.archive.pending.unlink(missing_ok=True)
                    except (VoiceError, OSError):
                        raise Problem(503, "save", "Save interrupted. Retry this same review.") from None
                if not item.outcome:
                    self.remaining += RESERVE_CENTS - math.ceil(result.cents)
                    self.remaining_ms += item.report.duration_ms - result.duration_ms
                    self.active = None
                item.result, item.outcome = result, outcome
            self.find(session, token)
            return item.presentation()


def operator_cue(rows,persona,now):
    """Provisional local aid. No tools, writes, availability claims or audio."""
    from .provider import Turn
    from ..booking.coach import coach
    from ..booking.preference import preference
    if sum(len(r["content"]) for r in rows)>12000:
        return ""
    turns=[Turn(role=r["role"],content=r["content"]) for r in rows if r["content"].strip()]
    if not turns or turns[-1].role!="user":
        return ""
    guide=coach(turns,persona)
    d=preference(turns,now,None)
    if d["status"]=="Withdrawn preference":
        return "Appointment preference withdrawn. No active request."
    parts=[]
    if d.get("date"):
        parts.append(" ".join(filter(None,[d["weekday"],d["date"],d.get("time"),d["status"]])))
    if guide["repeats"] or not parts:
        parts.append(guide["action"])
    return " · ".join(parts)


def voice_router(templates, studio):
    router = APIRouter()

    @router.get("/voice")
    async def page(request: Request):
        session = request.state.session
        return templates.TemplateResponse(request, "voice.html", {"csrf":session.csrf, "campaign":session.campaign})

    @router.get("/api/v1/voice")
    async def status(request: Request):
        return studio.status(request.state.session)

    @router.post("/api/v1/voice/saved")
    async def saved(request: Request, body: SavedAccess):
        return studio.claim_saved(request.state.session, body.code)

    @router.post("/api/v1/voice/review")
    async def review(request: Request, body: Approval):
        return studio.review(request.state.session, body)

    @router.post("/api/v1/voice/sessions")
    async def create(request: Request, body: Consent):
        return await studio.start(request.state.session, body)

    @router.post("/api/v1/voice/finish")
    async def finish(request: Request, body: Finish):
        session=request.state.session
        data=await studio.finish(session, body.review, body.refused)
        booking=getattr(request.app.state,"attended",None)
        if booking and data.get("transcript"):
            from ..booking.preference import preference
            from ..booking.coach import coach
            from ..core import Problem as BookingProblem
            turns=data["transcript"]
            try:
                now=datetime.now(timezone.utc)
                started=data.get("started_ms")
                anchor=datetime.fromtimestamp(started/1000,timezone.utc) if started else now
                slots=None
                if abs((now-anchor).total_seconds())<600:
                    slots=await asyncio.to_thread(booking.store.slots,booking.scope(session))
                data["preference"]=preference(turns,anchor,slots,booking.store.calendar)
                data["guidance"]=coach(turns,data["persona"])
            except (BookingProblem,ValueError,OverflowError,OSError):
                data["preference"]=None
        return data

    @router.post("/api/v1/voice/captions")
    async def captions(request: Request, body: Receipt):
        item = studio.find(request.state.session, body.review)
        if not item.call_id or not item.consent or item.withdrawn or studio.active != body.review:
            raise Problem(409, "inactive", "No active session.")
        if not studio.hosted or studio.adapter.mocked:
            return {"status":"unavailable", "turns":[]}
        if not item.monitor:
            item.monitor = Transcript()
            item.monitor.task = asyncio.create_task(item.monitor.stream(item.call_id,studio.adapter))
        turns=sorted(item.monitor.items.values(), key=lambda row:row["time"])
        reasons={stop_reason(row["content"]) for row in turns if row["role"]=="user"}
        if "withdraw" in reasons or item.monitor.stop=="withdraw":
            item.discard("spoken_caption")
            return {"status":"withdraw","turns":[]}
        if "refuse" in reasons or item.monitor.stop=="refuse":
            item.refusal=True
            if isinstance(item.archive,Archive):
                item.archive.stop_followup()
            return {"status":"refuse","turns":[]}
        if turns and getattr(request.app.state,"attended",None):
            signature=hashlib.sha256(repr(turns).encode()).hexdigest()
            if item.cue_key!=signature:
                try:
                    item.cue=operator_cue(turns,item.persona,datetime.now(timezone.utc))
                except (ValueError,OverflowError):
                    item.cue=""
                item.cue_key=signature
        return {"status":item.monitor.status, "turns":turns, "cue":item.cue}

    @router.post("/api/v1/voice/cancel")
    async def cancel(request: Request, body: Receipt):
        async with studio.lock:
            item=studio.find(request.state.session,body.review)
            if item.consumed or item.archive or item.call_id:
                raise Problem(409,"used","Only an unused approval can be cancelled.")
            del studio.reviews[body.review]
            return {"cancelled":True}

    @router.post("/api/v1/voice/discard")
    async def discard(request: Request, body: Withdrawal):
        async with studio.lock:
            item = studio.find(request.state.session, body.review)
            if body.confirmation=="spoken" and not item.withdrawn:
                raise Problem(403,"confirmation","A spoken withdrawal was not verified.")
            if not item.withdrawn:
                item.discard("confirmed_control")
            if studio.active == body.review:
                studio.active = None
            booking = request.app.state.booking
            if item.archive:
                from ..booking.routes import campaign_for
                from ..booking.storage import digest, Store
                scope = item.archive.scope
                # A saved S7 review can also revoke its linked record. Older S6 runs stay separate.
                store = booking.store if booking else None
                if not store and scope["campaign"] == campaign_for(scope["workspace"], "bb_s7"):
                    from ..booking.calendar import Calendar
                    store = Store(Calendar())
                if store and scope["campaign"] == campaign_for(scope["workspace"], store.name):
                    await asyncio.to_thread(store.withdraw, (scope["workspace"],scope["campaign"]),
                                            source=digest(scope))
            return {"local_deleted":True}

    @router.post("/api/v1/voice/recording")
    async def recording(request: Request, body: Receipt):
        item = studio.find(request.state.session, body.review)
        local = item.report is None and item.archive and item.outcome
        if not item.result or item.withdrawn or not (local or (studio.adapter and item.result.recording)):
            raise Problem(404, "missing", "No recording available.")
        try:
            if item.archive and item.archive.recording.exists():
                content = await asyncio.to_thread(item.archive.read_audio)
            else:
                if local:
                    raise VoiceError("recording_unavailable")
                if item.archive:
                    # Ask for a current signed URL. Never return it to the browser.
                    refreshed = await studio.adapter.result(item.report, item.call_id)
                    if item.withdrawn or withdrawn(refreshed.turns):
                        item.discard("spoken_audio_check")
                        raise VoiceError("withdrawn")
                    if (refreshed.duration_ms!=item.result.duration_ms or refreshed.cents!=item.result.cents
                            or refreshed.turns!=item.result.turns):
                        raise VoiceError("result_changed")
                    item.result = refreshed
                content = await studio.adapter.download(item.result)
                if item.archive and not item.withdrawn:
                    await asyncio.to_thread(item.archive.store_audio, content)
        except Exception:
            raise Problem(503, "recording", "Recording unavailable or incomplete.") from None
        studio.find(request.state.session, body.review)
        if item.withdrawn:
            if item.archive:
                item.archive.discard()
            raise Problem(403, "withdrawn", "Consent withdrawn.")
        source = item.outcome.origin if local else studio.origin
        return Response(content, media_type="audio/wav", headers={"Content-Disposition":f'attachment; filename="{source}-simulation.wav"',
            "X-Voice-Origin":source})

    # Allow only these two exact, locally installed ES modules. No CDN or runtime downloads.
    @router.get("/api/v1/voice/sdk/{module}")
    async def sdk(module: str, request: Request):
        studio.owner(request.state.session)
        paths = {"client.js": "retell-client-js-sdk/dist/index.m.js",
                 "events.js": "eventemitter3/dist/eventemitter3.esm.min.js"}
        if module not in paths:
            raise Problem(404, "sdk", "Unknown module.")
        folder=ROOT.parents[3] if getattr(request.app.state.access,"unified",False) else ROOT.parent
        source = (folder / "node_modules" / paths[module]).read_text(encoding="utf-8")
        if module == "client.js":
            source = browser_module(source)
        return Response(source, media_type="text/javascript")

    return router


def browser_module(source):
    """Adapt only the pinned 3.0.5 ESM response. Fail before reserving if these hooks change."""
    # The legacy token client logs the raw WHIP error body and emits only "Error starting call".
    # Forward only a known DOMException name or a three-digit gateway status instead.
    edits = {
        'from"eventemitter3"': 'from"./events.js"',
        'n.emit("error","Error starting call"),console.error("Error starting call",t)':
            'n.emit("error",safeStartError(t))',
        # Stop any stream granted after End/withdrawal closed the peer during a permission prompt.
        'r.localStream=t,r.localStream.getTracks()':
            'if(r.pc!==o){t.getTracks().forEach(x=>x.stop());throw Error("closed")}r.localStream=t,r.localStream.getTracks()',
    }
    for old, new in edits.items():
        if source.count(old) != 1:
            raise Problem(503, "sdk", "Review the installed voice SDK version.")
        source = source.replace(old, new)
    return source + """
function safeStartError(error) {
  const match = /^gateway WHIP POST failed: ([1-5][0-9]{2}) /.exec(error?.message)
  if (match) return 'gateway_' + match[1]
  return ['NotAllowedError','NotFoundError','NotReadableError','SecurityError','OverconstrainedError']
    .includes(error?.name) ? error.name : 'rtc_start'
}
"""
