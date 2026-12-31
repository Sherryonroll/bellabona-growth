"""Explicit operator-only launcher. Metadata GETs only until a separate in-browser consent and start."""
import asyncio
import logging
import os
import sys
import httpx
from tools.unified import configure


async def verify_profile(development):
    from app.voice.development import profile
    from app.voice.vault import unlock, VoiceError
    from app.voice.verify import inspect_agent
    from app.voice.studio import cached, checks
    if development:
        creds,reviewed=profile()
    else:
        _,reviewed=cached()
        creds=unlock()
    if not reviewed or creds.fingerprint!=reviewed.credential:
        raise VoiceError("profile_mismatch")
    async with httpx.AsyncHTTPTransport(trust_env=False,retries=0) as transport:
        report=await inspect_agent(creds,transport)
    if (checks(report) or report.credential!=reviewed.credential
            or report.configuration!=reviewed.configuration):
        raise VoiceError("profile_mismatch")
    return report


def launch():
    if not sys.stdin.isatty() or not sys.stdout.isatty() or os.environ.get("GROWTH_ISOLATED_TEST"):
        raise RuntimeError("Interactive console required")
    configure(attended=True)
    from app.voice.live import prepare
    from app.voice.studio import browser_module
    from app.core import ROOT
    from tools.showcase import main

    if sys.argv[1:]==["--history"]:
        from app.voice.studio import Studio,operator
        print("Private interactive history. Live start and microphone disabled.")
        print("LOCAL reads consented local evidence only. RESULTS also allows an explicit")
        print("check of a selected existing provider receipt. Neither mode creates calls.")
        choice=input("Type LOCAL or RESULTS to authorize this session: ")
        if choice not in ("LOCAL","RESULTS") or not operator():
            return
        studio=Studio()
        studio.archive_mode=True
        studio.results_access=choice=="RESULTS"
        main("unified",emma=studio,console=True)
        return
    if sys.argv[1:] not in ([],["--original"]):
        raise RuntimeError("Unknown attended mode")
    modules=ROOT.parents[3]/"node_modules"
    browser_module((modules/"retell-client-js-sdk/dist/index.m.js").read_text(encoding="utf-8"))
    (modules/"eventemitter3/dist/eventemitter3.esm.min.js").stat()
    development=not sys.argv[1:]
    print("Emma S9A.4 Development · Berlin calendar" if development else "Original Emma v0 · no calendar input")
    print("Authenticated metadata check only. No call starts from this console.")
    if input("Type VERIFY to inspect the existing Retell draft without changing it: ")!="VERIFY":
        return
    report=asyncio.run(verify_profile(development))
    # Keep this fresh report in memory only. Do not overwrite the previous evidence.
    studio=prepare(snapshot=lambda:("Stored",report),development=development)
    main("unified",emma=studio,console=True)


if __name__=="__main__":
    logging.disable(logging.CRITICAL)
    try:
        launch()
    except (Exception,KeyboardInterrupt) as exc:
        from app.voice.vault import VoiceError
        reason=str(exc) if isinstance(exc,VoiceError) else "Check the console, SDK, connectivity and local services."
        if reason=="cancelled":
            print("Approval cancelled. No live permit issued.")
            raise SystemExit(0)
        reason={
            "http_401":"Check the existing Retell operator credential.",
            "http_403":"Check read access to the approved Emma agent.",
            "http_404":"The configured Emma agent was not found.",
            "profile_unavailable":"Development pin unavailable. No fallback or live start.",
            "profile_mismatch":"Agent or settings differ from the approved fingerprint. Start blocked.",
            "wrong_agent":"The configured agent does not match Emma.",
            "unavailable":"Retell is unreachable. Check the network.",
            "timeout":"The Retell metadata check timed out.",
            "unverified_balance":"The checked prepaid balance must be 100–1000 whole US cents.",
            "existing_hold_or_insufficient_budget":"Check previous reservations and the remaining time and credit.",
        }.get(reason,reason)
        print("Attended launch stopped.",reason,"For offline practice, restart without -Emma.")
        raise SystemExit(1) from None

