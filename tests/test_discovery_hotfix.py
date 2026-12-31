"""Regression coverage for the attended Windows discovery bridge. Never open a provider."""
from copy import deepcopy
from uuid import uuid4

import pytest

from app.core import Problem
from tools import campaigns, discovery951 as d, research_review as review, order95, targeting as t
from tests.test_discovery951 import order, setup


def test_prepared_berlin():
    p=dict(t.defaults("Berlin"),industries=list(t.SECTORS))
    cmd=dict(target=1,minutes=10,purpose="Discovery",language="de+en")
    o=order95.plan(str(uuid4()),p,cmd,0,"mock")
    assert len(o["queries"])==12 and o["estimated"]==14 and o["area"]==["Berlin"]
    d.eligible(o,15)
    d.eligible(o,1)


def test_reviewed_area_only():
    p=dict(t.defaults(),area="Selected towns",towns=["Fürth","Erlangen"])
    o=order95.plan(str(uuid4()),t.profile(p),dict(target=1,minutes=10,purpose="Discovery",language="de+en"),0,"mock")
    assert o["area"]==["Nürnberg","Fürth","Erlangen"]
    assert all(town in o["queries"][0] for town in p["towns"])
    d.eligible(o,15)
    for patch in (dict(towns=[]),dict(towns=["Berlin"]),dict(city="Berlin"),dict(towns=["Stein","Stein"])):
        with pytest.raises(Problem):t.profile(dict(p,**patch))
    radius=dict(t.defaults(),area="Bounded towns",radius=15)
    limited=order95.specification(radius,o,o["id"])
    assert "Fürth" in limited["area"] and "Erlangen" not in limited["area"]


def test_replacement_and_stale_nonce(setup):
    w,a,posts=setup
    w.job.update(token=w.token,instance=d.INSTANCE)
    w.publish("Ready")
    with pytest.raises(Problem):campaigns.Campaigns().idle(w.read())
    w.read()["orders"].append(dict(a,id=str(uuid4())))
    with pytest.raises(d.Halt,match="sync"):w.wait()
    assert not posts


def test_restart_does_not_resurrect_a_seal(setup,monkeypatch):
    w,a,posts=setup
    w.job.update(token=w.token,instance=d.INSTANCE)
    w.publish("Ready")
    monkeypatch.setattr(d,"INSTANCE","unrelated process")
    state=d.inspect_order(a)
    assert state["state"]=="Stopped" and state["reason"]==d.OFFLINE and "token" not in state
    w.job.update(pending=True,reserved=1)
    w.publish("Running")
    assert d.inspect_order(a)["reason"]==d.UNCERTAIN
    assert not posts


def test_deadline_and_operator_cancel(setup,monkeypatch):
    w,a,posts=setup
    w.job.update(token=w.token,until=0)
    w.publish("Ready")
    state=d.inspect_order(a)
    assert state["reason"]==d.EXPIRED and "token" not in state
    a["cancel"]=dict(at=t.stamp())
    with pytest.raises(d.Halt,match="Cancelled"):w.wait()
    assert not posts


def test_reconciliation_blocks_lost_journal(setup):
    w,a,posts=setup
    w.ledger.update(workspace=w.order["workspace"])
    a["authorize"]=dict(seal=w.token)
    w.wait()
    assert posts
    review.reconcile(w.read(),w.ledger)
    for missing in ("ticket","price","record"):
        damaged=deepcopy(w.ledger)
        if missing=="ticket":damaged["tickets"].pop()
        if missing=="price":damaged["tickets"][-1]["cost"]=None
        if missing=="record":damaged["used"]={}
        with pytest.raises(d.Halt,match="receipt"):review.reconcile(w.read(),damaged)


def test_read_only_reconciliation_of_predecessors(setup):
    w,a,posts=setup
    w.ledger.update(workspace=w.order["workspace"])
    for prefix in ("de000001","de000002"):
        a["id"]=prefix+a["id"][8:]
        d.save(d.path(a),dict(binding=d.binding(a),state="Stopped",reserved=0,spent=0))
        review.reconcile(w.read(),w.ledger)
        d.save(d.path(a),dict(binding=d.binding(a),state="Stopped",reserved=1,spent=0))
        with pytest.raises(d.Halt):review.reconcile(w.read(),w.ledger)
    assert not posts


def test_test_process_cannot_open_real_account(monkeypatch):
    monkeypatch.setenv("GROWTH_ISOLATED_TEST","1")
    with pytest.raises(d.Halt):
        with review.account("invalid"):pytest.fail("Unexpected operator access")


def test_no_private_error_or_response_in_ui():
    assert "private" not in review.reason(RuntimeError("private"),None)
