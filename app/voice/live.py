"""Explicit operator entry point. Never run as an application startup hook."""
import asyncio
import getpass
import json
import logging
import math
import secrets
import sys
import time

from ..__main__ import main as serve
from .archive import Archive
from .evidence import identify, withdrawn
from .review import commercial
from .ledger import Ledger, RESERVE_CENTS, CEILING
from .provider import HostedRetell, Result
from .studio import Studio, Outcome, cached, checks, operator
from .vault import VAULT, VoiceError, unlock, dpapi

PHRASE = "APPROVE S6 LIVE VOICE TEST"


def prepare(snapshot=None, *, development=False):
    snapshot=snapshot or cached
    ws = operator()
    _, report = snapshot()
    issues = checks(report)
    if not ws or issues:
        for message in issues:
            print(message)
        raise VoiceError("review_draft_v0_before_launch")
    available, remaining_ms = Ledger(ws, "0"*32).balance()
    if available < RESERVE_CENTS or remaining_ms < report.duration_ms:
        raise VoiceError("existing_hold_or_insufficient_budget")
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise VoiceError("operator_console_required")
    label="Emma S9A.4 Development" if development else "Original Emma V2"
    print(f"{label}, draft v0. One fictional browser call up to {report.duration_ms/1000:g}s.")
    print(f"Reserve {RESERVE_CENTS} cents. Check workspace rates, analysis fees and no paid QA or extras.")
    print("Only after separate approval. Confirm prepaid trial, no cards, no auto recharge,")
    print("no subscriptions or account webhooks, and permission for hosted audio and private recording.")
    if input("Type CONFIRMED after checking every condition: ") != "CONFIRMED":
        raise VoiceError("cancelled")
    amount = input("Available prepaid trial balance in whole US cents, rounded down: ")
    if not amount.isdecimal() or not RESERVE_CENTS <= int(amount) <= 1000:
        raise VoiceError("unverified_balance")
    if input("Enter the separate live authorization phrase: ") != PHRASE:
        raise VoiceError("cancelled")
    if development:
        from .development import profile
        creds,pin=profile()
        if pin.configuration!=report.configuration:
            raise VoiceError("profile_mismatch")
    else:
        creds=unlock()
    if snapshot()[1] != report or report.credential != creds.fingerprint:
        raise VoiceError("credentials_changed")
    studio = Studio(snapshot=snapshot)
    studio.adapter = HostedRetell(creds, report)
    studio.remaining = min(available, int(amount), CEILING)
    studio.remaining_ms = remaining_ms
    studio.reviewed = report.configuration
    if development:
        studio.development_pin=pin.configuration
    studio.deadline = time.monotonic() + 900
    return studio


def saved_studio(amend=False):
    """Explicit, one-session grant. No credentials, adapter, live permit or provider reads."""
    ws = operator()
    if not ws or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise VoiceError("operator_console_required")
    tickets=sorted(VAULT.glob("*.ticket.dpapi"), key=lambda f:f.stat().st_mtime, reverse=True)
    if amend:
        from ..booking.routes import campaign_for
        eligible=[]
        for path in tickets:
            if path.is_symlink():
                continue
            info=json.loads(dpapi(path.read_bytes()))
            if (info["workspace"]==ws and info["campaign"]==campaign_for(ws,"bb_s7")
                    and not info.get("withdrawn")):
                archive=Archive(ws,info["campaign"],info["request"])
                if archive.notes.is_file() and archive.recording.is_file():
                    eligible.append(path)
                    print(len(eligible), time.strftime("%Y-%m-%d %H:%M local",time.localtime(path.stat().st_mtime)))
        if not eligible:
            raise VoiceError("no_saved_conversation")
        choice=int(input("Select the recorded simulation to review by number: "))
        if not 1<=choice<=len(eligible):
            raise VoiceError("invalid_selection")
        tickets=[eligible[choice-1]]
    for ticket in tickets:
        if ticket.is_symlink():
            continue
        scope = json.loads(dpapi(ticket.read_bytes()))
        if scope["workspace"] != ws or scope.get("withdrawn"):
            continue
        archive = Archive(ws, scope["campaign"], scope["request"])
        if archive.ticket != ticket or not archive.notes.is_file() or archive.notes.is_symlink():
            continue
        archive.require_consent()
        original = json.loads(dpapi(archive.notes.read_bytes()))
        if original["scope"] != archive.scope or original["outcome"].get("origin") != "live":
            continue
        outcome = Outcome.model_validate(original["outcome"])
        result = Result.model_validate({**original["result"],"recording":None})
        row = Ledger(ws, scope["campaign"]).get(scope["request"])
        if (outcome.workspace != ws or outcome.campaign != scope["campaign"]
                or outcome.consent.review != scope["request"] or row["call_id"] != outcome.call_id
                or not all((outcome.consent.recording,outcome.consent.hosted,outcome.consent.microphone))
                or result.cents is None or row["cents"] != math.ceil(result.cents)
                or row["duration_ms"] != result.duration_ms or result.duration_ms <= 0
                or withdrawn(result.turns) or not result.turns):
            raise VoiceError("scope_mismatch")
        facts = identify(result.turns)
        if outcome.evidence.stopped and not facts.stopped:
            facts = outcome.evidence
        if not amend:
            outcome.evidence, outcome.commercial = facts, commercial(facts)
            outcome.recording_available = archive.recording.is_file()
        studio = Studio()
        code = secrets.token_hex(12)
        studio.saved_grant = (code,archive,outcome,result)
        studio.deadline = time.monotonic()+600
        print("Saved conversation only. Enter this one-use code in Voice Studio within ten minutes:", code)
        return studio
    raise VoiceError("no_saved_conversation")


async def recover():
    """Never re-create an uncertain call. Retrieve only a matching receipt."""
    ws = operator()
    if not ws or not sys.stdin.isatty():
        raise VoiceError("operator_console_required")
    key = Ledger(ws, "0"*32).pending()
    if not key:
        raise VoiceError("no_outstanding_reservation")
    ticket = json.loads(dpapi((VAULT/(key+".ticket.dpapi")).read_bytes()))
    if ticket["workspace"] != ws or ticket["request"] != key:
        raise VoiceError("scope_mismatch")
    ledger = Ledger(ws, ticket["campaign"])
    row = ledger.get(key)
    context = row["context"]
    call = row["call_id"] or getpass.getpass("Existing Retell web call ID (masked), or Enter to find the original receipt: ")
    if input("Type RECOVER to read this existing result only: ") != "RECOVER":
        raise VoiceError("cancelled")
    if context.get("profile")=="development94":
        from .development import profile
        creds,report=profile()
        if report.configuration!=context.get("configuration"):
            raise VoiceError("profile_mismatch")
    else:
        creds=unlock()
        _,report=cached()
    if creds.fingerprint != context["credential"]:
        raise VoiceError("credentials_changed")
    if not report or report.version != context["version"]:
        raise VoiceError("wrong_version")
    adapter = HostedRetell(creds, report)
    adapter.receipt = key
    try:
        call = call or await adapter.lookup(report)
        result = await adapter.result(report, call)
        if result.cents is None:
            raise VoiceError("cost_pending")
        if not row["call_id"]:
            ledger.attach(key, call)
        if result.unjoined:
            ledger.settle(key, call, 0, 0)
            print("Retell confirmed no join, zero duration and zero charge. Reservation settled.")
            return
        archive = Archive(ws, ticket["campaign"], key)
        if ticket.get("withdrawn") or withdrawn(result.turns):
            archive.discard("spoken_result")
        elif input("Type KEEP only if recording consent still applies. Otherwise press Enter for cost only: ") == "KEEP":
            if not archive.notes.exists() and not archive.pending.exists():
                if context.get("profile")=="development94":
                    archive.checkpoint_result(result,archive.refusal.exists())
                else:
                    archive.save({**context, "booking":"none", "qualified":False, "review_state":"requires_human_review"}, result)
            if result.recording:
                archive.store_audio(await adapter.download(result))
        # Cost-only recovery must never revoke consent or delete existing evidence.
        ledger.settle(key, call, math.ceil(result.cents), result.duration_ms)
        print("Existing call reconciled. Review the private evidence. No new call was created.")
    finally:
        await adapter.transport.aclose()


if __name__ == "__main__":
    logging.disable(logging.INFO)
    try:
        if sys.argv[1:] == ["--recover"]:
            asyncio.run(recover())
        elif sys.argv[1:] == ["--amend"]:
            from ..booking.routes import Booking
            serve(voice=saved_studio(amend=True), booking=Booking(practice=False, amendments=True))
        elif sys.argv[1:] == ["--review"]:
            serve(voice=saved_studio())
        elif not sys.argv[1:]:
            serve(voice=prepare())
        else:
            raise VoiceError("unexpected_arguments")
    except VoiceError as exc:
        print("Voice Studio stopped:", str(exc))
        raise SystemExit(1) from None
    except (Exception, KeyboardInterrupt):
        print("Voice Studio stopped. Check local storage and any outstanding reservation.")
        raise SystemExit(1) from None
