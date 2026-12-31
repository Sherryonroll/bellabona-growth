"""Fully offline. No production service, credential or real order in these tests."""
from copy import deepcopy
from uuid import uuid4

import httpx
import pytest

from app.core import Problem
from app.research.provider import Gap,Tavily
from tools import targeting as t, discovery951 as d, order95
from tools.campaigns import current_order


def order(city="Hamburg",**kwargs):
    p=dict(t.defaults(city),area="Core city",industries=["Technology"])
    cmd=dict(dict(target=3,language="de+en",minutes=10,cap=15,purpose="Discovery"),**kwargs)
    return dict(order95.plan(str(uuid4()),p,cmd,0,"fixture"),epoch=3)


def report(n=0):
    return dict(account=dict(current_plan="Researcher",plan_limit=1000,plan_usage=749+n,paygo_usage=0,
                             paygo_limit=None),key=dict(usage=746+n,limit=None))


@pytest.mark.parametrize("city",["Nuremberg","Leipzig","Hamburg"])
def test_scope_and_order(city):
    o=order(city)
    d.eligible(o,15)
    assert o["estimated"]==9 and len(o["queries"])==3
    assert o["area"]==[d.area_market.core(city)]
    assert d.inspect_order(o,True)["state"]=="Approval required"
    db=dict(orders=[o],active=o["profile"],epoch=3)
    assert current_order(db)==o
    db["epoch"]+=1
    assert not current_order(db)
    with pytest.raises(d.Halt):d.eligible(dict(o,queries=["different"]),15)
    with pytest.raises(d.Halt):d.eligible(dict(o,cap=8),15)
    with pytest.raises(d.Halt):d.eligible(o,14)
    with pytest.raises(d.Halt):d.eligible(dict(o,authorize={}),15)


@pytest.mark.parametrize("bad",[dict(cap=16),dict(minutes=11),dict(target=4),dict(cap=0),dict(minutes=True),
                               dict(city="London"),dict(language="invalid")])
def test_limits(bad):
    with pytest.raises((ValueError,Problem)):order(**bad)


def test_closed_budget_and_meter():
    assert d.balance(report(),(435,435),dict(tickets=[]))["available"]==15
    assert d.balance(report(1),(435,435),dict(tickets=[dict(cost=1)]))["available"]==14
    assert d.balance(report(),(435,435),dict(tickets=[dict(cost=0)]*15))["available"]==0
    with pytest.raises(d.Halt):d.balance(report(),(435,435),dict(tickets=[dict(cost=None)]))
    for patch in [dict(paygo_usage=1),dict(paygo_limit=10),dict(auto_recharge=True),dict(current_plan="paid")]:
        data=report()
        data["account"].update(patch)
        with pytest.raises(Gap):d.balance(data,(435,435),dict(tickets=[]))
    data=report()
    data["key"]["limit"]=840
    with pytest.raises(Gap):d.balance(data,(435,435),dict(tickets=[]))


@pytest.fixture
def setup(monkeypatch,tmp_path):
    mock={}
    monkeypatch.setattr(d,"HOME",tmp_path)
    monkeypatch.setattr(d,"JOURNAL",tmp_path/"test")
    def save(path,data):
        mock[path]=deepcopy(data)
        path.touch()
    monkeypatch.setattr(d,"save",save)
    monkeypatch.setattr(d,"load",lambda path:deepcopy(mock[path]))
    monkeypatch.setattr(t,"publication",lambda *a:([],"none"))
    o=order()
    active=deepcopy(o)
    db=dict(workspace=o["workspace"],active=o["profile"],epoch=3,orders=[active])
    requests=[]
    def respond(request):
        if request.method=="GET":
            assert request.url.path=="/usage"
            return httpx.Response(200,json=report(len(requests)))
        assert mock[d.JOURNAL]["tickets"][-1]["cost"] is None
        requests.append(request.url.path)
        row=dict(url="https://atlasdemo.de/impressum",title="Atlasdemo GmbH",
                 content="Atlasdemo GmbH Software Standort Hamburg, Demoallee 11, 20095 Hamburg. "
                         "Am Standort Hamburg arbeiten 250 Mitarbeiter.")
        row["raw_content"]=row["content"]
        return httpx.Response(200,json=dict(usage=dict(credits=1),results=[row]))
    with Tavily("fixture",transport=httpx.MockTransport(respond),metered=True).client as client:
        w=d.Attended(o,lambda:db,client,(435,435),dict(tickets=[],used={}))
        yield w,active,requests


def test_seal_no_automatic_dispatch_replay_and_cancellation(setup):
    w,a,posts=setup
    w.job["token"]=w.token
    w.publish("Ready")
    assert d.inspect_order(w.order)["token"]==w.token
    with pytest.raises(d.Halt):w.run()
    a["authorize"]=dict(seal="wrong")
    with pytest.raises(d.Halt):w.run()
    a["authorize"]=dict(seal=w.token)
    a["minutes"]=7
    with pytest.raises(d.Halt):w.run()
    a["minutes"]=10
    a["cancel"]=True
    with pytest.raises(d.Halt):w.run()
    assert not posts


def test_metered_worker_with_mock_responses(setup):
    w,a,posts=setup
    a["authorize"]=dict(seal=w.token)
    w.wait()
    status=d.inspect_order(a)
    assert status["state"]=="Completed"
    assert 3<=len(posts)<=9 and status["spent"]==status["reserved"]==len(posts)
    assert status["repeatHits"]==2
    assert len(status["results"])==1 and status["results"][0]["missing"]
    assert status["results"][0]["site"].endswith("Hamburg")
    assert "token" not in status
    before=len(posts)
    with pytest.raises(d.Halt):w.run()
    assert len(posts)==before


def test_no_provider_no_progress(setup):
    w,a,posts=setup
    w.client.close()
    with pytest.raises(RuntimeError):w.meter()
    w.publish("Provider balance unavailable")
    assert d.inspect_order(a)["state"]=="Provider balance unavailable"
    assert not posts



def test_unsure_charge_stops_new_order(setup):
    w,active,posts=setup
    w.ledger["tickets"].append(dict(cost=None))
    active["authorize"]=dict(seal=w.token)
    with pytest.raises(d.Halt):w.run()
    assert not posts


def test_expiry_and_implementation_change_close_worker(setup,monkeypatch):
    w,active,posts=setup
    active["authorize"]=dict(seal=w.token)
    monkeypatch.setattr(d,"source_pin",lambda:"changed")
    with pytest.raises(d.Halt):w.run()
    w.job.update(until=0,token=w.token)
    w.publish("Ready")
    assert d.inspect_order(active)["state"]=="Stopped"
    assert not posts


def test_excess_and_non_discovery_are_preview_only():
    o=order(cap=6)
    assert d.inspect_order(o)["state"]=="Insufficient available allowance"
    for purpose in ("Refresh","Missing fields"):
        o=order(purpose=purpose)
        assert not o["queries"]
        assert d.inspect_order(o)["state"]=="Preparation only"
        with pytest.raises(d.Halt):d.eligible(o,15)


def test_wrong_city_is_not_evidence():
    o=order()
    cfg=order95.configuration(o,"Technology")
    row=next(t.practice_rows("Hamburg"))
    row["fields"]["address"]["value"]="Demoweg 1, 20095 Hamburg"
    assert d.review_result(row,cfg,o["profile"])["site"].endswith("Hamburg")
    for value in ("Hamburgstraße 1, 04103 Leipzig","Demoweg 1, Hamburg","Demoweg 1, 20095 Hamburg area"):
        row["fields"]["address"]["value"]=value
        assert d.review_result(row,cfg,o["profile"])["status"]=="Location unresolved"

