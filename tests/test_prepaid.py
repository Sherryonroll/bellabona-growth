"""Receipt accounting and objective-based dispatch. All usage and company data is synthetic."""
from copy import deepcopy
import httpx
import pytest

from tools import discovery951 as d
from tests.test_discovery951 import report, setup, order


def test_prepaid_not_programme():
    assert d.balance(report(1),(435,435),dict(tickets=[dict(cost=1)]))["available"]==250
    for n in (16,151,250,251):
        assert d.balance(report(n),(435,435),dict(tickets=[dict(cost=1)]*n))["available"]==251-n
    assert d.balance(report(),(435,435),dict(tickets=[dict(cost=0)]*46))["available"]==251


def test_key_ceiling_and_invalid_counts():
    data=report()
    data["key"]["limit"]=747
    assert d.balance(data,(435,435),dict(tickets=[]))["available"]==1
    for field in ("plan_usage","plan_limit","paygo_usage","paygo_limit"):
        for bad in (False,-1,0.5,"0"):
            with pytest.raises(d.Halt):
                d.balance(dict(data,account=dict(data["account"],**{field:bad})),(435,435),dict(tickets=[]))


@pytest.mark.parametrize("kind",["account","key","both"])
def test_counter_lag_holds_each_scope_once(setup,monkeypatch,kind):
    w,a,posts=setup
    w.ledger["tickets"].append(dict(cost=1))
    first=report(1)
    first["key"]["limit"]=997
    for k in ("account","key"):
        if kind in (k,"both"):first[k].update(report()[k])
    responses=iter([first,report(1)])
    def get(path,**kwargs):
        assert path=="/usage"
        return httpx.Response(200,request=httpx.Request("GET","https://example.invalid"),json=next(responses))
    monkeypatch.setattr(w.client,"get",get)
    assert w.meter()==250
    assert w.job["accountHold"]==int(kind in ("account","both"))
    assert w.job["keyHold"]==int(kind in ("key","both"))
    assert w.meter()==250
    assert w.job["accountHold"]==w.job["keyHold"]==0
    assert not posts
    with pytest.raises(d.Halt,match="unexpected"):
        d.balance(report(),(435,435),w.ledger)


def test_persistent_gap_holds_known_cost_unexpected_usage_blocks(setup):
    w,a,posts=setup
    w.ledger["tickets"].append(dict(cost=1))
    assert w.meter()==250
    assert w.job["balance"]==251
    assert w.meter()==250
    assert not posts
    with pytest.raises(d.Halt,match="unexpected"):
        d.balance(report(2),(435,435),w.ledger)
    with pytest.raises(d.Halt,match="receipt"):
        d.balance(report(),(435,435),dict(tickets=[dict(cost=None)]))


def test_prepaid_order_and_previous_permission():
    o=order(target=1)
    assert "cap" not in o
    d.eligible(o,1)
    with pytest.raises(d.Halt):d.eligible(o,0)
    with pytest.raises(d.Halt):d.eligible(dict(o,policy="9A.5.1"),250)
    with pytest.raises(d.Halt):d.eligible(dict(o,cap=999),250)


def test_old_estimate_cannot_be_reused_but_receipts_still_reconcile(setup):
    from tools import campaigns, research_review as review
    w,a,posts=setup
    a.update(policy="prepaid-workplace-v1",estimated=8)
    db=w.read()
    assert campaigns.current_order(db) is None
    with pytest.raises(d.Halt):d.eligible(a,250)
    a["authorize"]=dict(seal="old")
    binding=d.binding(a)
    d.save(d.path(a),dict(binding=binding,token="old",reserved=1,spent=1))
    w.ledger.update(workspace=a["workspace"],used={a["id"]:dict(binding=binding)},
                    tickets=[dict(order=a["id"],request="old-query",cost=1)])
    review.reconcile(db,w.ledger)
    w.ledger["tickets"].clear()
    with pytest.raises(d.Halt):review.reconcile(db,w.ledger)
    assert not posts


def test_no_search_replay_and_more_than_fifteen_requests(setup,monkeypatch):
    w,a,posts=setup
    a["authorize"]=dict(seal=w.token)
    w.ledger["used"][w.id]=dict()
    w.job.update(state="Running",approved=251)
    monkeypatch.setattr(d.time,"sleep",lambda s:None)
    w.cfg=d.configuration(w.order,"Technology")
    for n in range(20):
        w.subject=dict(domain="firmdemo"+str(n)+".de")
        query=d.lead_worker.targeted(w.cfg,w.subject,"address",0)
        w.request({},"search",dict(query=query))
        assert w.request({},"search",dict(query=query))==[]
    assert len(posts)==w.job["spent"]==20
    assert w.meter()==231



def test_new_employer_goal_skips_unresolved_and_duplicates(setup,monkeypatch):
    w,a,posts=setup
    o=order(target=1)
    w.order.update(o)
    w.id=o["id"]
    w.job["binding"]=d.binding(o)
    a.update(deepcopy(o),authorize=dict(seal=w.token))
    w.read().update(workspace=o["workspace"])
    def profiles():
        for i in [1,1,2]:
            yield dict(id=str(i),name="Example "+str(i))
        pytest.fail("The search continued after the first new verified workplace")
    def evidence(profile):
        accepted=profile["id"]=="2"
        row=dict(company=profile["name"],local=accepted,fields=dict(address=dict(
            status="Verified" if accepted else "Unknown",value="Testallee 1, 20095 Hamburg")))
        return row,dict(accepted=accepted,geography="City")
    monkeypatch.setattr(w,"discover",profiles)
    monkeypatch.setattr(w,"enrich_workplace",evidence)
    w.wait()
    assert w.job["added"]==w.job["duplicates"]==w.job["rejected"]==1
    assert len(w.job["evidence"])==1 and w.job["state"]=="Completed"


def test_reconciled_last_credit_stops_before_a_second_post(setup,monkeypatch):
    w,a,posts=setup
    w.ledger["used"][w.id]=dict()
    a["authorize"]=dict(seal=w.token)
    w.job.update(state="Running",approved=1)
    monkeypatch.setattr(d.time,"sleep",lambda s:None)
    w.request({},"search",dict(query=w.order["queries"][0]))
    with pytest.raises(d.Halt,match="prepaid"):
        w.request({},"search",dict(query=w.order["queries"][1]))
    assert len(posts)==w.job["spent"]==1


def test_missing_or_changed_billing_controls_are_not_lag(setup,monkeypatch):
    w,a,posts=setup
    reads=[]
    def get(path,**kwargs):
        reads.append(path)
        v=report()
        v["account"]["auto_topup_enabled"]=True
        return httpx.Response(200,request=httpx.Request("GET","https://example.invalid"),json=v)
    monkeypatch.setattr(w.client,"get",get)
    with pytest.raises(d.Halt,match="billing"):w.meter()
    assert reads==["/usage"] and not posts


def test_fixed_provider_totals_across_new_authorization_and_receipts(setup,monkeypatch):
    w,a,posts=setup
    a["authorize"]=dict(seal=w.token)
    w.ledger["tickets"].append(dict(order="earlier",cost=1))
    w.job["approved"]=250
    monkeypatch.setattr(d.time,"sleep",lambda s:None)
    reads=[]
    def get(path,**kwargs):
        reads.append(path)
        return httpx.Response(200,request=httpx.Request("GET","https://example.invalid"),json=report())
    monkeypatch.setattr(w.client,"get",get)
    w.wait()
    assert len(posts)==w.job["reserved"]==w.job["spent"]>1
    assert w.job["available"]==250-len(posts)
    assert w.job["accountHold"]==1+len(posts)
    assert w.job["added"]==1
    assert len(reads)==2  # Start and completion, with each intervening receipt debited locally.
    assert d.load(d.JOURNAL)["tickets"][0]["cost"]==1


def test_independent_lag_exhaustion_and_partial_regression():
    data=report()
    data["key"]["limit"]=747
    ledger=dict(tickets=[dict(cost=1)])
    assert d.balance(data,(435,435),ledger)["available"]==0
    assert d.balance(report(),(435,435),dict(tickets=ledger["tickets"]*251))["available"]==0
    for scope in ("account","key"):
        with pytest.raises(d.Halt,match="unexpected"):
            d.balance(report(),(435,435),dict(ledger,posted={scope:1}))
    with pytest.raises(d.Halt):
        d.balance(report(),(435,435),dict(ledger,settled=1))
