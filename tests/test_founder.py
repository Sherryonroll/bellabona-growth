"""Synthetic coverage for the private handover and the offline research ledger."""
from copy import deepcopy
import json
from uuid import uuid4

import pytest

from app.research import founder, ledger, prospect
from app.research.provider import Gap
from tests.test_commercial import config, fixture, project


def sample():
    row = dict.fromkeys(founder.COLUMNS)
    row.update(id="test", rank=1, score=5, components={"workplace": 5}, company="=1+1",
               qualified=False, draft_only=True, research_hold=True, potential=False,
               evidence=[{"fact": "Synthetic"}], workplace="Test branch")
    return row


def test_private_exports(tmp_path):
    ws, run = uuid4(), uuid4()
    rows = [sample()]
    assert "'=1+1" in founder.csv_bytes(rows).decode()
    transfer = json.loads(founder.json_bytes(rows))
    assert transfer["shortage"] == 10 and transfer["research_holds"] == ["test"]
    assert transfer["records"] == rows and not transfer["send_allowed"]
    folder = tmp_path / "founder" / str(ws)
    folder.mkdir(parents=True)
    view = {"records": [{"edition": 1}]}
    bundle = dict(rows=rows, schema=founder.VERSION, inventory=1, workspace=str(ws), run=str(run),
                  register_sha256=founder.row_digest(view["records"]), sha256=founder.row_digest(rows))
    (folder / (str(run)+".json")).write_text(json.dumps(bundle))
    assert founder.load(tmp_path, ws, run, view)["rows"] == rows
    assert founder.load(tmp_path, uuid4(), run, view) is None
    assert founder.load(tmp_path, ws, uuid4(), view) is None
    assert founder.load(tmp_path, ws, run, {"records": []}) is None
    for changes in (dict(research_hold=False), dict(score=6), dict(draft_only=False), dict(qualified=True)):
        with pytest.raises(ValueError):
            founder.handover([dict(rows[0], **changes)])


def history():
    first = dict(id=1, fingerprint="a", digest="first", attempt=1, workspace="w",
                 run="old", status="ok", measured=1, endpoint="search")
    second = dict(first, id=2, fingerprint="b", digest="second", run="new")
    prior = [dict(id=1, fingerprint="a")]
    receipt = dict(run="new", parent="old", closed=True, stage="closed", floor=708, last_balance=710,
                   baseline=dict(reserved=1, measured=1), ceiling=2, per_employer=1,
                   plan=[dict(company="test")], reservations=[dict(ticket=2, reported=1, company="test",
                   digest="second", endpoint="search", status="ok")])
    run = dict(id="new", workspace="w", state="review", config=dict(closed=True, parent="old",
               ceiling=2, reservations=1, reported=1, protected_floor=708))
    return [first, second], prior, [(receipt, prior+[dict(id=2, fingerprint="b")], run)]


def test_approved_append_and_legacy_limited_retry():
    rows, prior, ext = history()
    assert ledger.reconcile(rows, prior, ext, "old", "w") == dict(tickets=2, measured=2)
    rows[0].update(status="limited", measured=None)
    rows[1].update(run="old", attempt=2, digest="first")
    assert ledger.reconcile(rows, ext[0][1], [], "old", "w") == dict(tickets=2, measured=1)


@pytest.mark.parametrize("defect", ["missing", "modified", "duplicate", "foreign", "unknown", "overcharge",
                                    "new_order", "bad_parent", "reopened", "bad_id", "unapproved", "limit"])
def test_accounting_fails_closed(defect):
    rows, prior, ext = deepcopy(history())
    approval, entries, run = ext[0]
    if defect == "missing":
        rows.pop(0)
    elif defect == "modified":
        rows[0]["fingerprint"] = "changed"
    elif defect == "duplicate":
        rows[1]["digest"] = approval["reservations"][0]["digest"] = "first"
    elif defect == "foreign":
        run["workspace"] = "elsewhere"
    elif defect == "unknown":
        rows[1]["run"] = "other"
    elif defect == "overcharge":
        rows[1]["measured"] = 2
    elif defect == "new_order":
        rows.append(dict(rows[-1], id=3, digest="extra"))
    elif defect == "bad_parent":
        approval["parent"] = "other"
    elif defect == "reopened":
        run["config"]["closed"] = False
    elif defect == "bad_id":
        rows[1]["id"] = 1
    elif defect == "unapproved":
        ext.clear()
    else:
        approval["per_employer"] = 0
    with pytest.raises(Gap):
        ledger.reconcile(rows, prior, ext, "old", "w")


def test_closed_parent_binds_targets_and_ticket_order(monkeypatch):
    orders = [dict(digest="one", endpoint="search", slot=0)]
    gate = dict(closed=True, targets=["Test"], requests=orders)
    monkeypatch.setattr(ledger, "PARENT_PLAN", founder.row_digest([gate["targets"], orders]))
    rows = [dict(run="old", **orders[0])]
    ledger.parent_plan(gate, rows, "old")
    with pytest.raises(Gap):
        ledger.parent_plan(dict(gate, closed=False), rows, "old")
    with pytest.raises(Gap):
        ledger.parent_plan(dict(gate, targets=["Other"]), rows, "old")
    with pytest.raises(Gap):
        ledger.parent_plan(gate, rows, "foreign")


def test_signal_effects_on_p1():
    source = project(fixture())
    assert source["signals"]["move"]["event"] == "2026-11-12"
    assert source["signals"]["hiring"]["event"] == "2026-12-10"
    facts = prospect.facts(source, config())
    scores = []
    for keys, points in (([], 0), (["move"], 6), (["hiring"], 6), (["move", "hiring"], 10)):
        evidence = {k: source["signals"][k] for k in keys}
        result = prospect.evaluate(dict(facts, events=evidence), prospect.WEIGHTS)
        assert result["components"]["timing"]["points"] == points
        scores.append(result["score"])
        assert not result["stages"]["qualified"]
    assert scores == [68, 74, 74, 78]
