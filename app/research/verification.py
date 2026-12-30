"""Employer-only orders. No automatic retries of reserved requests."""
import json
import math
import time

from . import store
from .pilot import available
from .provider import Gap, destination, wait_seconds

CAPS = dict(initial=18, second=10, people=8, lunch=6, recovery=3)
FLOOR = 708


def ledger(db, *, offline=False, archive=None):
    g = db.execute("select * from verification" + ("" if offline else " for update")).fetchone()
    r = db.execute("""select b.reserved,b.ceiling,p.reserved a,p.closed ac,v.reserved b,v.closed bc,
        m.reserved c,m.closed cc,jsonb_array_length(f.requests) d,f.closed dc,
        jsonb_array_length(w.requests) e,w.closed ec,
        (select count(*) from usage) tickets,(select sum(measured) from usage) measured,
        (select sum(measured) from usage where run<>%s) prior,
        (select count(*) from usage where run=%s and (status<>'ok' or measured is null)) problems
        from budget b cross join pilot p cross join validation v cross join market m
        cross join focus f cross join workforce_gate w""", (g["run"], g["run"])).fetchone()
    n = len(g["requests"])
    from . import ledger as audit
    if audit.RECEIPTS or g["closed"] or offline:
        audit.require(g["closed"] and len(audit.manifest(audit.PREFIX, archive)) == 243+n)
        totals = audit.verify(db, g, archive)
        audit.require(totals["tickets"] == r["tickets"] and totals["measured"] == r["measured"])
        audit.require(tuple(r[k] for k in "reserved ceiling a ac b bc c cc d dc e ec".split())
                      == (146,146,14,True,36,True,20,True,15,True,12,True))
        audit.require(n <= sum(CAPS.values()) and not r["problems"])
        return g, r
    if (tuple(r[k] for k in "reserved ceiling a ac b bc c cc d dc e ec prior".split())
            != (146,146,14,True,36,True,20,True,15,True,12,True,213)
            or r["tickets"] != 243+n or n > 45 or r["measured"] > 213+n or r["problems"]):
        raise Gap("Stop and reconcile cumulative reservations")
    return g, r


def usable(g, now):
    a = g["reading"]
    if not a or g["cooldown"] > now or not 0 <= now-a["at"] < 120:
        return False
    spent = len(g["requests"])-a["position"]
    return 0 <= spent < 5 and a["left"]-spent > FLOOR


def delay(g, now):
    recent = [p["at"] for p in g["probes"] if p["at"] > now-600]
    return max(0, math.ceil(g["cooldown"]-now),
               math.ceil(recent[-9]+601-now) if len(recent) >= 9 else 0)


def observe(provider, run=None):
    # The worker singleton and locked row cover different processes. Hold the row
    # through the GET so another caller reuses the result, including a cooldown.
    for attempt in range(3):
        with store.tx(worker=True) as db:
            g, r = ledger(db)
            if run and (g["closed"] or g["run"] != run):
                raise Gap("Allocation unavailable")
            now = time.time()
            if run and usable(g, now):
                return
            wait = delay(g, now)
            if not wait:
                entry = dict(at=now, position=len(g["requests"]))
                reading = None
                try:
                    response = provider.client.get("/usage", headers={"Cache-Control":"no-cache"})
                    entry.update(status=response.status_code, retry=response.headers.get("Retry-After"))
                    if response.status_code == 429:
                        wait = max(15*2**attempt, wait_seconds(entry["retry"] or "60"))
                    else:
                        report = response.raise_for_status().json()
                        left = available(report, r["tickets"], r["measured"])
                        account, key = report["account"], report["key"]
                        reading = dict(at=now, position=entry["position"], left=left,
                                       plan=account["current_plan"], limit=account["plan_limit"],
                                       paygo=account["paygo_usage"], account=account["plan_usage"],
                                       key=key["usage"], key_limit=key["limit"])
                        entry.update(reading)
                except Exception as exc:
                    entry["failure"] = type(exc).__name__
                db.execute("""update verification set probes=probes||%s,reading=%s,cooldown=%s""",
                           (store.Jsonb([entry]), store.Jsonb(reading), time.time()+wait if wait else 0))
                if not wait:
                    if not reading:
                        break
                    print("Verified counters", reading, flush=True)
                    if not run:
                        return reading["left"]
                    if left > FLOOR:
                        return
                    break
        if attempt == 2 or wait > 90:
            break
        time.sleep(wait)
    raise Gap("Balance unavailable, cooling down or protected. No search sent.")


def target(g, slot):
    if (g["closed"] or type(slot) is not int or not 0 <= slot < len(g["targets"])
            or any(d["state"] == "pending" for d in g["direct"])):
        raise Gap("Invalid employer or incomplete direct request")
    t = g["targets"][slot]
    if t["quantity"] < 50 or not (t["initial"] or g["decision"]):
        raise Gap("Employer outside the current stage")
    return t


def check(g, a, pos):
    t = target(g, a["slot"])
    phase = a["phase"]
    orders = g["requests"]
    if (pos != len(orders) or phase not in CAPS or pos >= 45 or not a["reason"].strip()
            or sum(o["phase"] == phase for o in orders) >= CAPS[phase]
            or (phase == "initial") != (not g["decision"])
            or phase == "second" and t["initial"]
            or phase == "initial" and sum(o["slot"] == a["slot"] for o in orders) >= 3):
        raise Gap("Phase, sequence or employer cap")
    return t


def ticket(db, job, endpoint, digest):
    g, _ = ledger(db)
    a = job["dispatch"]
    check(g, a, job["position"])
    if (job["run"] != g["run"] or job["unit"] != "verify-"+str(job["position"])
            or not usable(g, time.time()) or db.execute(
                "select 1 from usage where digest=%s and status='ok'", (digest,)).fetchone()):
        raise Gap("Invalid lease, repeat search or stale balance")
    item = dict(a, digest=digest, endpoint=endpoint, at=time.time())
    db.execute("update verification set requests=requests||%s", (store.Jsonb([item]),))


def pages(db, g, slot):
    data = db.execute("select digest,response from usage where run=%s order by id", (g["run"],)).fetchall()
    result = []
    for a, record in zip(g["requests"], data, strict=True):
        if a["digest"] != record["digest"]:
            raise Gap("Ticket sequence mismatch")
        if a["slot"] == slot:
            result.extend(record["response"] or [])
    return result


def payload(db, g, a, t):
    if "terms" in a:
        terms = a["terms"]
        if not terms.strip() or len(terms) > 250:
            raise Gap("Specific query required")
        return "search", dict(query=f'"{t["employer"]}" Nürnberg {terms}')
    rows = pages(db, g, a["slot"])
    indices = a["indices"]
    if (not 1 <= len(indices) <= 5 or any(type(i) is not int or not 0 <= i < len(rows)
            or rows[i]["source"] != "search" for i in indices)):
        raise Gap("Select retained employer search hits")
    urls = [rows[i]["url"] for i in indices]
    if len(set(urls)) != len(urls) or not all(map(destination, urls)):
        raise Gap("Invalid extract targets")
    return "extract", dict(urls=urls)


def advance(run, review):
    """Require a complete supervised review and distinct supported workplaces."""
    with store.tx(worker=True) as db:
        g, _ = ledger(db)
        expected = {i for i,t in enumerate(g["targets"]) if t["initial"]}
        if (g["run"] != run or g["closed"] or g["decision"] or review.get("systematic_issue") is not False
                or {r["slot"] for r in review["subjects"]} != expected or len(review["subjects"]) != 6
                or {r["slot"] for r in g["requests"]} != expected):
            raise Gap("Initial review required")
        workplaces = set()
        estimates = set()
        for row in review["subjects"]:
            slot = row["slot"]
            if row.get("address"):
                target(g, slot)
                page = pages(db, g, slot)[row["page"]]
                if (not row["reason"].strip() or len(row["address"]) < 12
                        or row["address"] not in page["text"] or row["host"] != destination(page["url"])):
                    raise Gap("Verify workplace and source")
                workplaces.add(row["host"])
                if row["defensible"]:
                    estimates.add(row["host"])
        if len(workplaces) < 3 or len(estimates) < 2:
            raise Gap("Insufficient workplace attribution")
        db.execute("update verification set decision=%s", (store.Jsonb(review),))


def close(run):
    with store.tx(worker=True) as db:
        if not db.execute("update verification set closed=true where run=%s returning run", (run,)).fetchone():
            raise Gap("Unknown allocation")
        if db.execute("""update jobs set state='cancelled',token=null where run=%s
                        and state in ('queued','running')""", (run,)).rowcount:
            db.execute("update runs set state='partial' where id=%s", (run,))


def replay(name, rows, cfg, *, extractor=None, limit=8, cache=None):
    """No acquisition capability. Use the same classifier as ordinary commercial jobs."""
    from . import blocks, worker
    if not cfg.commercial:
        raise Gap("Commercial campaign required")
    profile=blocks.resolve(name,rows)
    doc=worker.classify(profile,rows,cfg,None,[],provider=extractor,limit=limit,cache=cache)
    return dict(profile=profile,document=doc)


def checkpoint(ws,run,pos,name,rows,cfg):
    """Retryable CPU/GPU-only step. A checkpoint never owns a network budget."""
    from uuid import UUID
    from .extraction import Ollama
    from .blocks import digest, source_id
    folder=store.PRIVATE/"extraction"/str(UUID(str(ws)))/str(UUID(str(run)))
    folder.mkdir(exist_ok=True,parents=True)
    identity=digest(name,str(pos),*(source_id(row) for row in rows))
    target=folder/(identity+".json")
    if target.exists():
        return json.loads(target.read_bytes())
    result=replay(name,rows,cfg,extractor=Ollama(),cache=folder/"calls")
    tmp=target.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,ensure_ascii=False,default=str),encoding="utf-8")
    tmp.replace(target)
    return result


def execute(provider, run, start):
    ws = (store.PRIVATE/"operator").read_text().strip()
    orders = json.loads((store.PRIVATE/f"verify-{run}-{start}.json").read_bytes())
    if not provider.metered or not 1 <= len(orders) <= 6:
        raise Gap("Supervised batch required")
    provider.pilot_run = run
    for pos, a in enumerate(orders, start-1):
        with store.tx(ws, worker=True) as db:
            g, _ = ledger(db)
            t = check(g, a, pos)
            if g["run"] != run or not db.execute("select 1 from runs where id=%s and workspace=%s",
                                                  (run, ws)).fetchone():
                raise Gap("Incorrect run")
            endpoint, body = payload(db, g, a, t)
        observe(provider, run)
        unit = "verify-"+str(pos)
        with store.tx(ws, worker=True) as db:
            check(ledger(db)[0], a, pos)
            if db.execute("select 1 from jobs where state in ('queued','running')").fetchone():
                raise Gap("Reconcile pending jobs first")
            db.execute("update runs set state='queued' where id=%s", (run,))
            db.execute("insert into jobs(workspace,run,unit) values(%s,%s,%s)", (ws, run, unit))
        try:
            job = store.claim(only=run)
            if not job or job["unit"] != unit or job["attempts"] != 1:
                raise Gap("Lease unavailable")
            job.update(verification=True, position=pos, dispatch=a)
            provider.request(job, endpoint, body)
            if not job["request_stats"]["reserved"]:
                raise Gap("Unexpected cache hit")
            # Finish the metered unit first. Reclassification cannot replay a provider order.
            store.finish(job, "review")
            with store.tx(ws,worker=True) as db:
                current,_=ledger(db)
                retained=pages(db,current,a["slot"])
            checkpoint(ws,run,pos,t["employer"],retained,store.Settings.model_validate(job["config"]))
            print("Verification", pos+1, job["request_stats"], flush=True)
        except BaseException:
            close(run)
            raise
