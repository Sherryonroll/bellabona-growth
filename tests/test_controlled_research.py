"""Policy tests. No network or local credentials required."""
import httpx
import pytest

from app.research import lead_account as acct, store
from app.research.provider import Tavily, Gap


def report(used=251,limit=None):
    return dict(account=dict(current_plan="Researcher",plan_limit=1000,plan_usage=used,
                             paygo_usage=0,paygo_limit=None),key=dict(usage=used-3,limit=limit))


def test_holds_survive_new_policy_and_restart():
    assert acct.reconcile(report(),0,0)["safe"]==711
    assert acct.reconcile(report(253),4,2)["safe"]==707
    assert acct.reconcile(report(276),25,25)["available"]==0
    assert acct.reconcile(report(),25,0)["safe"]==686


@pytest.mark.parametrize("used,held,spent",[(252,0,0),(251,26,25),(251,2,3),(251,-1,0),(250,0,0)])
def test_shared_or_invalid(used,held,spent):
    with pytest.raises(Gap):
        acct.reconcile(report(used),held,spent)


@pytest.mark.parametrize("key,value",[("paygo_limit",5),("paygo_usage",1),("paygo_enabled",True),
                                      ("auto_recharge",True),("current_plan","Paid")])
def test_paid_rejected(key,value):
    raw=report()
    raw["account"][key]=value
    with pytest.raises(Gap):
        acct.reconcile(raw,0,0)


def test_tighter_key_limit_and_protected_floor():
    assert acct.reconcile(report(limit=373),25,0)["safe"]==100
    assert acct.reconcile(report(limit=349),0,0)["available"]==1
    with pytest.raises(Gap):
        acct.reconcile(report(limit=348),1,0)


def test_unbound_stage_makes_no_request(monkeypatch):
    monkeypatch.setattr(store,"DB","bb_s82_stage")
    requests=[]
    provider=Tavily("fixture",transport=httpx.MockTransport(requests.append))
    with pytest.raises(Gap):
        provider.request({},"search",{"query":"not authorized"})
    provider.client.close()
    assert requests==[]
