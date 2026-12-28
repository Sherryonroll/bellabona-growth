"""Staging only, with HTTPX transport doubles and zero external requests."""
import os
from uuid import uuid4
import httpx

if __name__=="__main__":
    os.environ["BB_RESEARCH_STAGE"]="1"

from app.research import store as s
from app.research.provider import Tavily, Gap, Retry
from app.research.worker import step


def exercise():
    assert s.DB=="bb_s3_stage"
    ws=s.PRIVATE.joinpath("operator").read_text().strip()
    cfg=s.Settings(city="Nürnberg",persona="Office Manager",target=1)
    calls=[]
    def mock(req):
        calls.append(req.url.path)
        if req.url.path=="/usage":
            return httpx.Response(200,json={"account":{"current_plan":"Researcher","plan_limit":1000,"plan_usage":1}})
        row=dict(url="https://testlicht.de/team",title="Testlicht GmbH",content="Nürnberg",
                 raw_content="Testlicht GmbH • Teststraße 4, 90402 Nürnberg • Das Nürnberger Team umfasst 85 Personen.\nHR Director: Toni Testhafen\nWir bieten einen Essenszuschuss.")
        return httpx.Response(200,json={"results":[row],"usage":{"credits":1}})
    provider=Tavily("synthetic",httpx.MockTransport(mock))
    with s.tx(worker=True) as db:
        db.execute("update budget set reserved=0,ceiling=3,blocked_until=null")
    run=s.start(ws,"one","a",cfg,uuid4())
    judge=lambda c:{"status":"supported"}
    assert step(provider,judge)
    assert step(provider,judge)
    with s.tx(ws) as db:
        doc=db.execute("select document from snapshots where run=%s",(run,)).fetchone()["document"]
        assert {"address","local","buyer","employer_lunch"}<={r["field"] for r in doc["claims"] if r["status"]=="supported"}
    from app.research.recovery import prepare
    child=prepare(ws,run)
    assert prepare(ws,run)==child and child!=run
    before=list(calls)
    assert step(None,judge,only=child) and calls==before
    with s.tx(ws) as db:
        assert db.execute("select count(*) n from snapshots where run in (%s,%s)",(child,run)).fetchone()["n"]==2
        assert db.execute("select screening from runs where id=%s",(child,)).fetchone()["screening"]
    ws=uuid4()
    run=s.start(ws,"two","b",cfg,uuid4())
    job=s.claim()
    def timeout(req):
        if req.url.path=="/usage":
            return mock(req)
        calls.append("timeout")
        raise httpx.ReadTimeout("simulated")
    offline=Tavily("synthetic",httpx.MockTransport(timeout))
    for query in ("test","test","different"):
        try:
            offline.request(job,"search",{"query":query})
            raise AssertionError
        except Gap as e:
            if query=="different":
                assert "allowance" in str(e)
    assert calls.count("timeout")==1
    s.finish(job,"partial")
    with s.tx(worker=True) as db:
        db.execute("update budget set ceiling=30")
    run=s.start(ws,"three","c",cfg,uuid4())
    job=s.claim()
    assert provider.request(job,"search",{"query":"one  city"})==provider.request(job,"search",{"query":"One city"})
    assert calls.count("/search")==2
    def limit(req):
        if req.url.path=="/usage":
            return mock(req)
        return httpx.Response(429,headers={"Retry-After":"9"})
    try:
        Tavily("synthetic",httpx.MockTransport(limit)).request(job,"search",{"query":"new"})
        raise AssertionError
    except Retry as e:
        assert e.wait==9
    s.finish(job,"partial")
    with s.tx(worker=True) as db:
        db.execute("update budget set blocked_until=null")
    bounded=s.start(uuid4(),"capped","d",cfg,uuid4())
    discovery=s.claim()
    assert discovery["run"]==bounded
    s.finish(discovery,"completed",profiles=[dict(id="testlicht.de",name="Testlicht",seeds=[],ceiling=1)])
    unit=s.claim()
    unit["ceiling"]=1
    provider.request(unit,"search",{"query":"staff"})
    provider.request(unit,"search",{"query":"Staff"})
    try:
        provider.request(unit,"search",{"query":"second"})
        raise AssertionError
    except Gap as exc:
        assert "Company allowance" in str(exc)
    assert calls.count("/search")==3
    with s.tx(unit["workspace"]) as db:
        assert db.execute("select profile from companies where run=%s",(bounded,)).fetchone()["profile"]["reserved"]==1
    s.finish(unit,"partial")
    print("PASS per-company reservation limit, mock discovery to snapshot, timeout replay suppression, budget ceiling, normalized cache, 429")


if __name__=="__main__":
    exercise()
