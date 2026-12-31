"""Synthetic tests for the post-discovery workplace pass. No external transport."""
from datetime import date
import httpx
import pytest
from app.core import Problem
from tests.test_discovery951 import setup
from tests.test_employer_discovery import run, HIT, PAGE, OFFICE
from tools import discovery951 as d, research_review as review, city_records, targeting as t


def test_usage_is_bounded_even_with_fifteen_dispatches(setup,monkeypatch):
    w,a,posts=setup
    a["authorize"]=dict(seal=w.token)
    w.ledger["used"][w.id]=dict()
    w.job.update(state="Running",approved=251)
    monkeypatch.setattr(d.time,"sleep",lambda s:None)
    reads=[]
    get=w.client.get
    def track(*args,**kw):
        reads.append(args)
        return get(*args,**kw)
    monkeypatch.setattr(w.client,"get",track)
    w.meter()
    for i in range(15):
        w.subject=dict(domain="firm"+str(i)+".de")
        q=d.lead_worker.targeted(w.cfg,w.subject,"address",0)
        w.request({},"search",dict(query=q))
    assert len(reads)==1
    assert w.job["available"]==236 and len(posts)==15
    assert w.meter()==236
    assert w.job["accountHold"]==0


def test_usage_failure_reports_safe_endpoint_and_stops(setup,monkeypatch):
    w,a,posts=setup
    def rate(*args,**kw):
        return httpx.Response(429,request=httpx.Request("GET","https://example.invalid/usage"),
            headers={"Retry-After":"120"},json=dict(detail="secret response"))
    monkeypatch.setattr(w.client,"get",rate)
    with pytest.raises(d.Halt,match="GET /usage.*429"):w.meter()
    assert w.job["providerError"]["retryAfter"]==120
    assert "secret response" not in str(w.job) and not posts


def test_machine_files_are_never_extracted(setup,monkeypatch):
    links=[dict(HIT,url="https://norddemo.de/"+s) for s in ("llms.txt","robots.txt","sitemap.xml","impressum","kontakt")]
    w,requests=run(setup,monkeypatch,[*links,HIT],{PAGE:OFFICE})
    assert w.job["added"]==1 and requests==["/search","/extract"]
    assert not any(url.endswith((".txt",".xml")) for url in w.checked)
    assert w.job["discoveryCredits"]==1 and w.job["extractRequests"]==1


def test_candidate_failure_does_not_stop_next_verified_site(setup,monkeypatch):
    bad=dict(HIT,title="Büro Berlin | Erstdemo",url="https://erstdemo.de/kontakt")
    w,requests=run(setup,monkeypatch,[bad,HIT],{PAGE:OFFICE})
    assert w.job["added"]==1 and w.job["rejected"]==1
    queued=city_records.queue(w.read(),w.order["workspace"],"Berlin",w.job["evidence"])
    assert [r["company"] for r in queued]==["Erstdemo"]
    assert not city_records.queue(w.read(),"other","Berlin",[])
    assert not city_records.queue(w.read(),w.order["workspace"],"Hamburg",[])


def test_historical_pending_candidate_manual_evidence(setup,monkeypatch):
    w,a,posts=setup
    a.update(authorize=dict(seal=w.token),policy="employer-discovery-v1")
    j=dict(binding=d.binding(a),token=w.token,state="Stopped",audit=[
        dict(company="Norddemo GmbH",domain="norddemo.de",outcome="Rejected",reason="No address"),
        dict(company="Norddemo GmbH",domain="norddemo.de",outcome="Pending",reason="Check"),
        dict(company="Officedemo",domain="officedemo.de",outcome="Pending",reason="Check")],results=[])
    d.save(d.path(a),j)
    db=w.read()
    ws=a["workspace"]
    queue=city_records.queue(db,ws,"Hamburg",[])
    assert len(queue)==2
    selected=next(r for r in queue if r["domain"]=="norddemo.de")
    address="Demoweg 12, 20095 Hamburg"
    evidence=dict(value=address,reference="https://norddemo.de/kontakt",date=date.today().isoformat(),
        excerpt="Norddemo GmbH lists its operating office at "+address,confirm=True)
    for change in (dict(value="Demo 12, 10178 Berlin"),dict(reference="https://norddemo.de.evil.com"),
            dict(reference="https://norddemo.de/llms.txt"),dict(excerpt="A registered office only at "+address),
            dict(confirm=False),dict(date="2020-01-01")):
        with pytest.raises(Problem):city_records.verify_candidate(db,ws,selected,dict(evidence,**change),"operator")
    city_records.verify_candidate(db,ws,selected,evidence,"operator")
    rows=city_records.inventory([],db,ws,"Hamburg")
    assert len(rows)==1 and rows[0]["fields"]["address"]["value"]==address
    assert len(city_records.queue(db,ws,"Hamburg",rows))==1
    assert not city_records.inventory([],db,ws,"Berlin")
    assert not city_records.inventory([],db,"other","Hamburg")
    item=t.evaluate(rows[0],a["profile"],[])
    assert not item["ready"] and not item["qualified"] and item["status"]=="Research required"
    assert d.load(d.path(a))==j and not posts


def test_usage_limit_survives_restart(setup):
    w,a,posts=setup
    for _ in range(10):w.meter()
    restarted=d.Attended(w.order,w.read,w.client,w.prior,d.load(d.JOURNAL))
    with pytest.raises(d.Halt,match="check limit reached"):restarted.meter()
    assert restarted.job["usageChecks"]==0 and not posts
    restarted.ledger["usageReads"][0]-=602
    assert restarted.meter()==251


@pytest.mark.parametrize("code,cost",[(401,0),(403,0),(429,0),(500,1),(422,None),(404,2)])
def test_candidate_does_not_override_account_or_receipt_stop(setup,monkeypatch,code,cost):
    w,a,posts=setup
    a["authorize"]=dict(seal=w.token)
    w.ledger["used"][w.id]=dict()
    w.job.update(state="Running",approved=251)
    w.subject=dict(domain="firmdemo.de")
    w.meter()
    def respond(req):
        posts.append(req.url.path)
        return httpx.Response(code,json=dict(usage=dict(credits=cost)) if cost is not None else {})
    with httpx.Client(base_url="https://example.invalid",transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(w,"client",client)
        with pytest.raises(d.Halt,match="POST /extract.*"+str(code)) as stopped:
            w.request({},"extract",dict(urls=["https://firmdemo.de/kontakt"]))
    assert posts==["/extract"] and w.job["candidateErrors"]==[]
    pending=cost not in (0,1)
    assert w.job["pending"]==pending and (d.UNCERTAIN in str(stopped.value))==pending
    assert d.load(d.JOURNAL)["tickets"][-1]["cost"]==(None if pending else cost)
