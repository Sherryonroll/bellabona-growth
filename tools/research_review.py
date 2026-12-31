"""An ordinary HTTP session cannot supply the independent desktop decision."""
from contextlib import contextmanager
import json
import os
import subprocess
import sys
import threading
import time

import httpx
from app.core import ROOT, Problem
from tools import discovery951 as d
from tools.order95 import POLICY

BUSY = "Another operator check or worker is active. Finish that review first."
DECLINED = "Operator check declined or closed. No research started."
CONNECTION = "The research service was unavailable. Check connectivity and the last reservation."
FAILURE = "Worker failed. Refresh the campaign and reconcile the protected record before continuing."
ORIGINAL = "8e7f982895c5c49ae4f13fdae28e58d7617a0594a5dc13d3026380e6984027bd"
gate = threading.Lock()


def verify_build():
    project = ROOT.parent
    d.guard((project/"Discovery-951.sha256").read_text().strip() == ORIGINAL, d.INTEGRITY)
    previous="6c6cdf607e9e44d4435a2098821c9a932c63b5ea7e0b268731fd9317e193808f"
    d.guard((project/"Discovery-Hotfix.sha256").read_text().strip()==previous,d.INTEGRITY)
    prepaid="e0636d78e4ea65b4bc73cc8a1d7bcebfcd8b6336d320c9518d3bb4e581c4535a"
    d.guard((project/"Discovery-Prepaid.sha256").read_text().strip()==prepaid,d.INTEGRITY)
    usage="bbf4144f2e538a5078559145ca76d1db461deb6a0089a6a88dc25bda0fbd81b2"
    d.guard((project/"Discovery-Usage.sha256").read_text().strip()==usage,d.INTEGRITY)
    employers="bd6b14b915fb856f6fa11ab1daf2164cb31cb7d93cbd89c48e814afdd27359ca"
    d.guard((project/"Discovery-Employers.sha256").read_text().strip()==employers,d.INTEGRITY)
    pin=project/"Discovery-Workplaces.sha256"
    d.guard(pin.resolve()==pin and d.source_pin()==pin.read_text().strip(),d.INTEGRITY)


def reconcile(db, ledger):
    """No new work with an incomplete charge or a missing prior reservation."""
    tickets = ledger["tickets"]
    d.guard(ledger["workspace"] == db["workspace"], d.SYNC)
    d.guard(all(type(t.get("cost")) is int and t["cost"] in (0, 1)
                and t["order"] in ledger["used"] for t in tickets), d.UNCERTAIN)
    requests={(t["order"],t["request"]) for t in tickets}
    d.guard(len(requests)==len(tickets),d.UNCERTAIN)
    linked=set()
    for old in db["orders"]:
        if old.get("policy") not in ("9A.5.1","prepaid-workplace-v1","prepaid-workplace-v2",POLICY):continue
        if not old.get("authorize"):
            if old["id"][:8] in ("de000001","de000002"):
                job = d.load(d.path(old))
                d.guard(job["binding"] == d.binding(old) and job["state"] == "Stopped"
                        and job["reserved"] == job["spent"] == 0 and old["id"] not in ledger["used"], d.UNCERTAIN)
            continue
        job = d.load(d.path(old))
        if old["id"] in ledger["used"]:
            linked.add(old["id"])
            d.guard(ledger["used"][old["id"]]["binding"]==d.binding(old),d.UNCERTAIN)
        receipts = [t for t in tickets if t["order"] == old["id"]]
        d.guard(job["binding"] == d.binding(old) and job.get("token") == old["authorize"]["seal"]
                and not job.get("pending") and job["reserved"] == len(receipts)
                and job["spent"] == sum(t["cost"] for t in receipts), d.UNCERTAIN)
    d.guard(linked==set(ledger["used"]),d.UNCERTAIN)


@contextmanager
def account(ws):
    d.guard(not os.getenv("GROWTH_ISOLATED_TEST") and not os.getenv("GROWTH_SEALED_RESEARCH"))
    with d.lock("research-worker") as held:
        d.guard(held, BUSY)
        with d.lead_account.exclusive():
            prior = d.historical(ws)
            ledger = d.load(d.JOURNAL) if d.JOURNAL.exists() else dict(workspace=ws,tickets=[],used={})
            secret = d.dpapi((d.lead_account.archive()/"s3-preflight"/"tavily.dpapi").read_bytes()).decode("ascii").strip()
            d.guard(secret.startswith("tvly-") and len(secret)<=512)
            with d.Tavily(secret,metered=True).client as client:
                del secret
                yield client, prior, ledger


def desktop(order, job, console):
    p = order["profile"]
    info = dict(prefix=order["id"][:8], city=p["city"], persona=p["persona"], area=order["area"],
                minimum=p["minimum"], maximum=p["maximum"], sectors=order["sectors"], language=order["language"],
                target=order["target"], minutes=order["minutes"], estimated=order["estimated"],
                balance=job["balance"], available=job["available"], queries=order["queries"])
    if console:
        from tools.research_prompt import summary
        print(summary(info))
        phrase = "APPROVE "+info["prefix"]
        return input("Type "+phrase+" or press Enter to decline: ").strip() == phrase
    # No HTTP callback, credentials or user-controlled arguments. The trusted desktop
    # process alone receives the keystrokes and returns the decision on its private pipe.
    result = subprocess.run([sys.executable,"-I","-B","-X","utf8",str(ROOT.parent/"tools/research_prompt.py")],
        input=json.dumps(info).encode(),capture_output=True,timeout=185,check=False,
        env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","TEMP","TMP","LOCALAPPDATA")},
        creationflags=subprocess.CREATE_NO_WINDOW)
    return result.returncode == 0 and result.stdout == b"approved"


def reason(error,worker):
    if worker and any(t.get("cost") is None for t in worker.ledger["tickets"]):
        if isinstance(error,d.Halt) and d.UNCERTAIN in str(error):return str(error)
        return (d.REJECTED+" " if isinstance(error,httpx.HTTPStatusError) else "")+d.UNCERTAIN
    if isinstance(error,d.Halt):return str(error) or d.INVALID
    if isinstance(error,httpx.HTTPStatusError):return d.REJECTED
    if isinstance(error,httpx.HTTPError):return CONNECTION
    if isinstance(error,subprocess.TimeoutExpired):return d.EXPIRED
    if isinstance(error,KeyboardInterrupt):return d.STOPPED
    return FAILURE


def operate(order,read,console=False):
    worker = None
    try:
        verify_build()
        d.check_active(read(),order)
        d.eligible(order)
        with account(order["workspace"]) as (client,prior,ledger):
            d.check_active(read(),order)
            d.guard(not d.path(order).exists(),BUSY)
            worker = d.Attended(order,read,client,prior,ledger)
            if not console:worker.job["instance"]=d.INSTANCE
            worker.publish("Preparing")
            reconcile(read(),ledger)
            d.guard(order["id"] not in ledger["used"],d.UNCERTAIN)
            available=worker.meter()
            d.guard(available>0,d.LIMIT)
            worker.job["approved"]=available
            worker.job["until"]=time.time()+180
            worker.publish("Awaiting authorization")
            if not desktop(order,worker.job,console):
                raise d.Halt(d.EXPIRED if time.time()>=worker.job["until"] else DECLINED)
            d.guard(time.time()<worker.job["until"],d.EXPIRED)
            verify_build()
            d.guard(worker.source==d.source_pin(),d.INTEGRITY)
            d.check_active(read(),order)
            d.guard(worker.meter(recent=True)==available,d.MISMATCH)
            if console:print("Return to Discover and confirm within three minutes. Keep this window open.")
            worker.wait()
    except (Exception,KeyboardInterrupt) as error:
        message=reason(error,worker)
        state="Stopped" if isinstance(error,(d.Halt,KeyboardInterrupt)) and not (worker and worker.job.get("pending")) else "Failed"
        if worker:
            worker.job["reason"]=message
            worker.publish(state)
        if console:
            print(message)
            raise d.Halt(message) from None
        return message


def begin(campaign,order):
    from copy import deepcopy
    from tools.targeting import require
    require(not campaign.test and not os.getenv("GROWTH_SEALED_RESEARCH") and not d.path(order).exists(),
            "Use a fresh, unsealed discovery order.")
    require(gate.acquire(blocking=False), BUSY)
    ident = d.binding(order)
    campaign.checking = (ident, None)
    def run():
        message = FAILURE
        try:
            message = operate(deepcopy(order),lambda:campaign.read(order["workspace"]))
        finally:
            campaign.checking = (ident, message or d.SYNC)
            gate.release()
    try:
        threading.Thread(target=run,name="attended-research",daemon=True).start()
    except Exception:
        gate.release()
        campaign.checking = (ident, FAILURE)
        raise Problem(503,"worker",FAILURE) from None
