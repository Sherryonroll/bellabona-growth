"""Offline reconciliation. A reviewed receipt can account for past spend, never authorize a call."""
import hashlib
import json
from collections import Counter

from . import store
from .provider import Gap

# Trust only reviewed, private manifests. Further allocations require separate approval.
PARENT_PLAN = "084a87130cef0d19c9e353b2b40da3a6ef615bf83fd3eea57d661fe3a5553c91"
PREFIX = ("s4-verify/usage-after.json", "d86e73e1b8e6c820a1d0c5e234a8508634c47e83ec0745e4e6fbc441d4175053")
RECEIPTS = (
    (("s4-checkpoint-a/allocation.json", "85f172552dfa1f6f927b381c7b8e7cdfd16a02445177af46b4d45975ef4b8871"),
     ("s4-checkpoint-a/usage-after.json", "d38ab6235c44700730d66edd103e8ad59d6fdb7bda41d3cd6146a1a12b2afa98")),
)


def require(ok):
    if not ok:
        raise Gap("Ledger integrity or allocation mismatch. No research authorized.")


def manifest(spec, archive=None):
    path, digest = spec
    try:
        raw = ((archive or store.PRIVATE.parent) / path).read_bytes()
    except OSError:
        raise Gap("Approved private ledger evidence unavailable.") from None
    require(hashlib.sha256(raw).hexdigest() == digest)
    return json.loads(raw)


def reconcile(rows, history, extensions, parent, workspace):
    """Match the entire ordered stream, including historical unsuccessful reservations."""
    observed = [dict(id=r["id"], fingerprint=r["fingerprint"]) for r in rows]
    require(observed[:len(history)] == history)
    require(len({r["id"] for r in rows}) == len(rows))
    require(all(str(r["workspace"]) == workspace for r in rows))
    seen = {}
    for r in rows:
        prior = seen.get(r["digest"])
        # Legacy throttled attempts retain their original ticket and fingerprint.
        if prior:
            require(prior["status"] == "limited" and prior["run"] == r["run"]
                    and r["attempt"] == prior["attempt"] + 1)
        seen[r["digest"]] = r

    offset = len(history)
    measured = sum(r["measured"] or 0 for r in rows[:offset])
    runs = {str(r["run"]) for r in rows[:offset]}
    require(parent in runs)
    for receipt, signed_rows, run in extensions:
        orders = receipt["reservations"]
        key = receipt["run"]
        require(key not in runs and receipt["parent"] == parent and receipt["closed"] is True
                and receipt["stage"] == "closed" and run and str(run["id"]) == key
                and str(run["workspace"]) == workspace and run["state"] == "review")
        cfg = run["config"]
        require(cfg["closed"] is True and cfg["parent"] == parent
                and cfg["ceiling"] == receipt["ceiling"] >= len(orders)
                and cfg["reservations"] == len(orders)
                and cfg["protected_floor"] == receipt["floor"] >= 708
                and receipt["last_balance"] >= receipt["floor"])
        require(receipt["baseline"] == dict(reserved=offset, measured=measured))
        require(len(signed_rows) == offset + len(orders) and observed[:len(signed_rows)] == signed_rows)
        employers = {s["company"] for s in receipt["plan"]}
        counts = Counter()
        charged = 0
        for order, row in zip(orders, rows[offset:len(signed_rows)], strict=True):
            company = order["company"]
            counts[company] += 1
            require(company in employers and counts[company] <= receipt["per_employer"]
                    and str(row["run"]) == key and row["id"] == order["ticket"]
                    and order["digest"] == row["digest"] and order["endpoint"] == row["endpoint"]
                    and row["attempt"] == 1 and order["status"] == row["status"] == "ok"
                    and type(row["measured"]) is int and row["measured"] in (0, 1)
                    and row["measured"] == order["reported"])
            charged += row["measured"]
        require(charged == cfg["reported"])
        measured += charged
        offset = len(signed_rows)
        runs.add(key)
        parent = key
    require(offset == len(rows))
    return dict(tickets=offset, measured=measured)


def parent_plan(gate, rows, parent):
    # The usage rows alone cannot detect retargeting a closed worker order.
    plan = json.dumps([gate["targets"], gate["requests"]], sort_keys=True,
                      ensure_ascii=False, separators=(",", ":")).encode()
    require(gate["closed"] is True and hashlib.sha256(plan).hexdigest() == PARENT_PLAN)
    require([(r["digest"], r["endpoint"]) for r in rows if r["run"] == parent]
            == [(a["digest"], a["endpoint"]) for a in gate["requests"]])


def verify(db, gate, archive=None):
    try:
        private = archive / "bb_s3" if archive else store.PRIVATE
        workspace = (private / "operator").read_text().strip()
        rows = db.execute("""select u.id,u.digest,u.run,u.status,u.measured,u.endpoint,u.attempt,
            r.workspace,md5(row_to_json(u)::text) fingerprint
            from usage u join runs r on r.id=u.run order by u.id""").fetchall()
        parent = gate["run"]
        parent_plan(gate, rows, parent)
        extensions = []
        for allocation, fingerprints in RECEIPTS:
            receipt = manifest(allocation, archive)
            run = db.execute("select id,workspace,state,config from runs where id=%s",
                             (receipt["run"],)).fetchone()
            extensions.append((receipt, manifest(fingerprints, archive), run))
        return reconcile(rows, manifest(PREFIX, archive), extensions, str(parent), workspace)
    except (OSError, KeyError, TypeError, ValueError):
        raise Gap("Invalid private reconciliation evidence.") from None


if __name__ == "__main__":
    from .verification import ledger
    with store.tx(worker=True) as db:
        db.execute("set transaction read only")
        gate, totals = ledger(db, offline=True)
        require(gate["closed"])
        print("Closed · reservations", totals["tickets"], "· reported", totals["measured"])
