"""Private receipt index. Consent is checked again for every evidence operation."""
import asyncio
from datetime import datetime, timezone
from decimal import Decimal
import math

from fastapi import Request

from ..booking.preference import preference, snapshot
from ..booking.storage import digest
from ..core import Problem
from .evidence import identify, withdrawn
from .provider import COMPANY, HostedRetell, Result, SCENARIO, variables
from .review import commercial
from .studio import Consent, Outcome, Receipt, Review, Withdrawal
from .vault import VoiceError, unlock


def calendar_approved(studio):
    return bool(studio.hosted and studio.adapter.creds.development and studio.development_pin
                and studio.reviewed==studio.development_pin==studio.adapter.report.configuration)


def allowed(row):
    c=row["context"]
    return (c.get("origin")=="live" and c.get("scenario")==SCENARIO and c.get("approved") is True
            and c.get("simulation") is True and c.get("consent")==dict(hosted=True,microphone=True,recording=True)
            and c.get("variables")==variables(c["persona"]))


def verified(archive,row):
    saved=archive.read(archive.notes)
    o=Outcome.model_validate(saved["outcome"])
    result=Result.model_validate(dict(saved["result"],recording=None))
    if (o.origin!="live" or o.call_id!=row["call_id"] or o.persona!=row["context"]["persona"]
            or o.agent_version!=row["context"]["version"] or not allowed(row)
            or not all((o.consent.hosted,o.consent.recording,o.consent.microphone))
            or row["request"].hex!=o.consent.review
            or archive.scope!=dict(workspace=o.workspace,campaign=o.campaign,request=o.consent.review)
            or result.duration_ms!=o.duration_ms or row["duration_ms"]!=result.duration_ms
            or result.cents is None or result.cents!=o.cost_cents or math.ceil(result.cents)!=row["cents"]
            or withdrawn(result.turns)):
        raise VoiceError("scope_mismatch")
    return o,result


def describe(row,archive,case,active):
    key=row["request"].hex
    view=dict(review=key,created=row["created"],duration=row["duration_ms"],reserved=row["cents"],
              call=row["call_id"],state="Interrupted",commercial="Unknown",decision="Unreviewed",
              appointment="Unconfirmed",audio=False,transcript=False,can_read=False,can_retry=False,
              can_fetch=False,needs_check=True)
    try:
        archive.require_consent()
    except (OSError,ValueError,VoiceError):
        return dict(view,state="Expired or deleted",decision="Access closed",needs_check=False,call=None)
    if case and case["removed"]:
        return dict(view,state="Expired or deleted",decision="Access closed",needs_check=False,call=None)
    view.update(persona=row["context"]["persona"],company=COMPANY,can_fetch=bool(row["call_id"]))
    if archive.refusal.exists():
        view.update(commercial="Declined")
    if case and case["status"]:
        view.update(decision="Reviewed",commercial=case["status"],case=str(case["id"]),
                    appointment="Booked" if case["booked"] else "Saved without booking")
    if row["duration_ms"]==0 and row["cents"]==0:
        return dict(view,state="Interrupted",decision="Did not join",can_fetch=False)
    if archive.notes.is_file() and row["cents"] is not None:
        o,result=verified(archive,row)
        both={t.role for t in result.turns}=={"agent","user"}
        audio=archive.recording.is_file() and not archive.recording.is_symlink()
        if not case or not case["status"]:
            interest=o.evidence.facts.get("interest",{}).get("value")
            view.update(decision="Awaiting review" if both else "Verification required",
                        commercial="Declined" if o.evidence.stopped else
                        str(interest).title()+" interest" if interest else "Needs review")
        view.update(state="Completed" if both else "Processing",end=result.end_reason,successful=result.successful,
                    cost=str(Decimal(str(result.cents))/100),transcript=bool(result.turns),
                    can_read=both,can_fetch=not audio or not both,audio=audio,
                    needs_check=not both or bool(o.review_flags or o.evidence.flagged)
                    or bool(o.evidence.date and not o.evidence.accepted))
    elif archive.pending.is_file():
        payload=archive.read(archive.pending)
        ready=payload["result"].get("cents") is not None and bool(payload["result"].get("turns"))
        view.update(state="Processing failed" if ready else "Processing",can_retry=ready)
    elif active:
        view.update(state=active,can_fetch=False)
    return view


def restore(studio,session,archive,row,booking):
    outcome,result=verified(archive,row)
    if {t.role for t in result.turns}!={"agent","user"} or not result.duration_ms:
        raise VoiceError("incomplete")
    token=row["request"].hex
    if studio.active:
        raise Problem(409,"active","Finish the current conversation first.")
    # Only the consented evidence enters this session. There is no fresh call permit.
    item=Review(studio.owner(session),session.campaign.revision,outcome.persona,None,
                session.expires,consumed=True,call_id=outcome.call_id,archive=archive,
                outcome=outcome,result=result,consent=outcome.consent,resumed=True)
    if getattr(studio,"inline",False) and studio.adapter:
        studio.deadline=0
        studio.used=True
    studio.reviews={token:item}
    return dict(review=token)


async def retrieve(studio,archive,ledger,row,local,store,identity):
    """Fetch at most one exact existing web receipt. No list, create or reserve path."""
    archive.require_consent()
    key=row["request"].hex
    context=row["context"]
    refusal=archive.refusal.exists()
    if archive.pending.exists():
        refusal |= archive.read(archive.pending)["refusal"]
    adapter=None
    if local:
        pending=archive.read(archive.pending)
        result=Result.model_validate(dict(pending["result"],recording=None))
    else:
        if not studio.results_access:
            raise Problem(403,"offline","Use the attended history launcher with RESULTS to check this receipt.")
        development=context.get("profile")=="development94"
        if development:
            from .development import profile
            creds,report=profile()
        else:
            _,report=studio.snapshot()
        if (not report or report.credential!=context["credential"] or report.version!=context["version"]
                or report.configuration!=context["configuration"]):
            raise VoiceError("credentials_changed")
        if not development:
            creds=unlock()
        if creds.fingerprint!=report.credential:
            raise VoiceError("credentials_changed")
        adapter=HostedRetell(creds,report)
        adapter.receipt=key
    try:
        if adapter:
            result=await adapter.result(report,row["call_id"])
        archive.require_consent()
        if not result.unjoined and not withdrawn(result.turns) and not archive.notes.exists():
            archive.checkpoint_result(result,refusal)
        if withdrawn(result.turns):
            archive.discard("spoken_result")
            store.withdraw(identity,source=digest(archive.scope))
            if result.cents is not None:
                ledger.settle(key,row["call_id"],math.ceil(result.cents),result.duration_ms)
            raise VoiceError("withdrawn")
        if result.cents is None:
            raise VoiceError("cost_pending")
        if result.unjoined:
            ledger.settle(key,row["call_id"],0,0)
            return
        old=None
        if archive.notes.exists():
            old=archive.read(archive.notes)
            prev=old["result"]
            if (prev["cents"]!=result.cents or prev["duration_ms"]!=result.duration_ms
                    or prev["turns"] and prev["turns"]!=result.model_dump()["turns"] and (
                        {t["role"] for t in prev["turns"]}=={"agent","user"}
                        or prev["turns"]!=result.model_dump()["turns"][:len(prev["turns"])])
                    or old["outcome"].get("call_id")!=row["call_id"]):
                raise VoiceError("result_changed")
        if row["cents"] is not None and (math.ceil(result.cents)!=row["cents"] or row["duration_ms"]!=result.duration_ms):
            raise VoiceError("settlement_conflict")
        if not old or old["result"]["turns"]!=result.model_dump()["turns"]:
            facts=identify(result.turns)
            flags=[]
            if refusal:
                facts.stopped=True
                facts.interest=facts.accepted=None
                flags.append("Live refusal. No follow-up.")
            if result.duration_ms>context["reserved_ms"] or result.cents>context["reserved_cents"]:
                flags.append("Review cost and duration limits.")
            if {t.role for t in result.turns}!={"agent","user"}:
                flags.append("Incomplete final transcript.")
            outcome=Outcome(origin="live",workspace=archive.scope["workspace"],campaign=archive.scope["campaign"],
                call_id=row["call_id"],persona=context["persona"],consent=Consent(review=key,**context["consent"]),
                commercial=commercial(facts),evidence=facts,agent_version=context["version"],
                started_ms=result.started,ended_ms=result.ended,duration_ms=result.duration_ms,
                estimated_cents=round(result.duration_ms*11/60000,3),cost_cents=result.cents,
                recording_available=bool(result.recording or archive.recording.exists()),
                extraction_fields=result.extracted,review_flags=flags)
            archive.save(outcome.model_dump(),result)
        ledger.settle(key,row["call_id"],math.ceil(result.cents),result.duration_ms)
        archive.pending.unlink(missing_ok=True)
        if adapter and result.recording and not archive.recording.exists():
            archive.store_audio(await adapter.download(result))
    finally:
        if adapter:
            await adapter.transport.aclose()


def attach(app,studio,booking):
    store=booking.store
    def calendar(scope):
        return snapshot(store.calendar,datetime.now(timezone.utc),store.slots(scope))
    if calendar_approved(studio) or getattr(studio,"inline",False):
        studio.calendar_source=calendar

    def scope(request):
        session=request.state.session
        studio.owner(session)
        return booking.scope(session)

    @app.post("/api/v1/voice/attempts")
    async def attempts(request:Request):
        identity=scope(request)
        def read():
            rows=studio.ledger_factory(*identity).attempts()
            cases=store.attempts(identity)
            items=[]
            for row in rows:
                if not allowed(row):
                    continue
                key=row["request"].hex
                archive=studio.archive_factory(*identity,key)
                active=None
                if studio.active==key:
                    item=studio.reviews.get(key)
                    active="Processing" if item and getattr(item,"processing",False) else (
                        "In progress" if item and item.monitor and item.monitor.status=="listening" else "Connecting")
                try:
                    entry=describe(row,archive,cases.get(digest(archive.scope)),active)
                except (KeyError,ValueError,VoiceError,OSError):
                    entry=dict(state="Processing failed",review=key,created=row["created"],needs_check=True)
                items.append(entry)
            return dict(items=items,local=studio.archive_mode,fetch=studio.results_access)
        async with studio.lock:
            data=await asyncio.to_thread(read)
            scope(request)
            return data

    @app.post("/api/v1/voice/withdraw-attempt")
    async def withdraw_attempt(request:Request,body:Withdrawal):
        if not studio.archive_mode or body.confirmation!="withdraw-and-delete":
            raise Problem(403,"confirmation","Confirm withdrawal in private history.")
        async with studio.lock:
            identity=scope(request)
            ledger=studio.ledger_factory(*identity)
            rows=await asyncio.to_thread(ledger.attempts,body.review)
            if len(rows)!=1 or rows[0]["request"].hex!=body.review or not allowed(rows[0]):
                raise Problem(404,"missing","Receipt unavailable.")
            scope(request)
            archive=studio.archive_factory(*identity,body.review)
            try:
                archive.require_consent()
                archive.discard("history_control")
            except (OSError,ValueError,VoiceError):
                raise Problem(409,"withdrawal","Cannot verify removal. Check the original receipt.") from None
            studio.reviews.pop(body.review,None)
            await asyncio.to_thread(store.withdraw,identity,source=digest(archive.scope))
            return {"local_deleted":True}

    @app.post("/api/v1/voice/{action}")
    async def recover(action:str,request:Request,body:Receipt):
        if not studio.archive_mode or action not in ("resume","results","retry"):
            raise Problem(403,"history","Close this session and use -History to reopen private evidence.")
        async with studio.lock:
            identity=scope(request)
            ledger=studio.ledger_factory(*identity)
            rows=await asyncio.to_thread(ledger.attempts,body.review)
            if len(rows)!=1 or not rows[0]["call_id"] or not allowed(rows[0]):
                raise Problem(404,"missing","Receipt unavailable.")
            row=rows[0]
            archive=studio.archive_factory(*identity,body.review)
            try:
                archive.require_consent()
                case=(await asyncio.to_thread(store.attempts,identity)).get(digest(archive.scope))
                state=describe(row,archive,case,None)
                scope(request)
                if action=="resume" and state["can_read"]:
                    return restore(studio,request.state.session,archive,row,booking)
                if not ((action=="retry" and state["can_retry"]) or (action=="results" and state["can_fetch"])):
                    raise VoiceError("unavailable")
                await retrieve(studio,archive,ledger,row,action=="retry",store,identity)
                scope(request)
                return dict(checked=True)
            except (OSError,ValueError,VoiceError,TimeoutError,KeyError):
                raise Problem(409,"review","Evidence unavailable or still processing. Check consent, receipt and storage. No new call was made.") from None

