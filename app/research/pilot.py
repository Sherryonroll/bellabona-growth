"""One run, one nonrenewable allocation. Service balance probes never dispatch research."""
from . import store
from .provider import Gap


def available(report, reserved, measured):
    account, key = report["account"], report["key"]
    def count(value):
        if type(value) is not int or value < 0:
            raise Gap("Untrusted usage counter.")
        return value
    if (str(account["current_plan"]).lower() not in ("researcher","free","free tier","researcher (free)")
            or count(account["plan_limit"]) != 1000 or count(account["paygo_usage"]) != 0):
        raise Gap("Free plan unavailable.")
    used, personal = count(account["plan_usage"]), count(key["usage"])
    if "limit" not in key:
        raise Gap("API key limit not available.")
    limit = key["limit"]
    key_left = count(limit)-personal if limit is not None else 1000-personal
    if personal > used or measured > reserved:
        raise Gap("Usage disagreement requires review.")
    outside = max(4, used-personal+1, used-measured)
    return min(1000-used, 1000-reserved-outside, key_left)


def probe(provider):
    response=provider.client.get("/usage", headers={"Cache-Control":"no-cache"})
    if getattr(response,"status_code",None)==429:
        raise Gap("Account check rate limited. Do not dispatch research.")
    report=response.raise_for_status().json()
    with store.tx(worker=True) as db:
        b = db.execute("""select b.reserved,b.ceiling,p.reserved extra,p.closed,
            (select count(*) from usage) tickets,
            (select sum(measured) from usage) measured,
            (select sum(measured) from usage where run is distinct from p.run) prior
            from budget b cross join pilot p""").fetchone()
        if db.execute("select to_regclass('research.workforce_gate') t").fetchone()["t"]:
            from .workforce_first import reconcile
            return reconcile(db,report)
        if db.execute("select to_regclass('research.focus') t").fetchone()["t"]:
            from .focus import reconcile
            return reconcile(db,report)
        if db.execute("select to_regclass('research.market') t").fetchone()["t"]:
            from .market import reconcile
            return reconcile(db,report)
        if db.execute("select to_regclass('research.validation') t").fetchone()["t"]:
            from .validation import reconcile
            return reconcile(db,report)
    if (b["reserved"], b["ceiling"], b["prior"], b["tickets"]) != (146,146,123,146+b["extra"]):
        raise Gap("Ledger mismatch.")
    balance = available(report, b["tickets"], b["measured"])
    print("Account", report["account"]["plan_usage"], "key", report["key"]["usage"],
          "key limit", report["key"].get("limit"), "conservative", balance, "pilot", b["extra"], flush=True)
    return balance


def ticket(db, run):
    a = db.execute("""update pilot set reserved=reserved+1
        where run=%s and reserved<ceiling and not closed and not exists
        (select 1 from usage u where u.run=pilot.run and u.status<>'ok') returning reserved""",(run,)).fetchone()
    if not a:
        raise Gap("No open pilot allocation for this run.")


def permit(provider, job):
    if provider.pilot_run != job["run"] or not provider.metered:
        raise Gap("Use the designated pilot worker.")
    # Serial pilot lane only. At most five calls between independent usage readings.
    import time
    if provider.allowance <= 0 or time.monotonic() >= provider.valid_until:
        try:
            provider.allowance = min(5, probe(provider)-800)
        except Exception:
            provider.pilot_run=None
            raise Gap("Usage check failed. Pilot stopped.") from None
        provider.valid_until = time.monotonic()+120
    if provider.allowance <= 0:
        provider.pilot_run=None
        raise Gap("Pilot balance floor reached.")
    provider.allowance -= 1


def supervise(provider, run, step):
    provider.pilot_run = run
    while provider.pilot_run:
        with store.tx(worker=True) as db:
            row = db.execute("""select reserved,ceiling,closed,
                exists(select 1 from jobs where run=p.run and unit='discover' and state in ('queued','running')) discovery,
                exists(select 1 from usage where run=p.run and status<>'ok') problem,
                exists(select 1 from jobs where run=p.run and state='failed') failed
                from pilot p where run=%s""",(run,)).fetchone()
        if not row or row["closed"] or row["problem"] or row["failed"] or row["reserved"]>=row["ceiling"]:
            print("Supervision checkpoint",row)
            return
        if not step(provider,judge=None,only=run):
            return
        if row["discovery"]:
            print("Discovery checkpoint. Review before enrichment.")
            return
