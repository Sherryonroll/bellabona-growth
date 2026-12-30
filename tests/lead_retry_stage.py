"""Explicit offline PostgreSQL rehearsal. Uses a throwaway labelled, memory-only instance."""
import os
import sys
os.environ["BB_RECOVERY_STAGE"]="1"

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from uuid import uuid4

import httpx
import psycopg
import pytest

from app.campaign import Campaign
from app.core import Problem
from app.research import api, lead_account, lead_permit, lead_pilot, lead_retry, lead_worker, store
from app.research.provider import Tavily, Gap, reserve
from tools import recovery_stage as stage, lead_demo as demo, lead_retry as setup
from tests.test_controlled_research import report


@contextmanager
def isolated():
    docker=stage.docker
    real_connect=psycopg.connect
    container="bb-s82-qa-"+uuid4().hex[:10]
    def local(*args,**kw):
        assert kw["dbname"]=="bb_s82_stage" and kw["host"]=="127.0.0.1"
        return real_connect(*args,**dict(kw,port=54330))
    def ephemeral(*args,**kw):
        if args[0]=="run":
            args=("run","--rm","--tmpfs","/var/lib/postgresql/data:rw",*args[1:])
        return docker(*args,**kw)
    with tempfile.TemporaryDirectory(dir="private") as folder:
        root=Path(folder).resolve()
        stage.BASE=setup.BASE=demo.BASE=store.PRIVATE=root
        stage.CONTAINER=setup.CONTAINER=container
        stage.docker=ephemeral
        stage.PORT=54330
        try:
            stage.setup()
            identity=setup.schema()
            with patch.object(psycopg,"connect",local),patch.object(lead_account,"history",lambda:None):
                yield identity
        finally:
            marker=docker("inspect","--format",'{{index .Config.Labels "s82"}}',container,check=False)
            if marker.returncode==0 and marker.stdout.strip()==(root/"operator").read_text():
                docker("stop",container)


def scenario(identity,full=False):
    ws=lead_pilot.workspace()
    run=uuid4()
    campaign=Campaign(city="Bremen",persona="Office Manager")
    cfg=lead_permit.Config(grant_id=str(run),provider="tavily",city=campaign.city,persona=campaign.persona,
                           commercial=True,target=5,pool_limit=5,limit=25)
    employers=[dict(id=f"F{i}",name=f"Test{i}",domain=f"fixture{i}.de",hold=True,legacy_rank=i+1,
                    seeds=[],ceiling=5,origin="fixture") for i in range(5)]
    raw=lead_worker.focus_bytes(cfg,ws,employers)
    path=lead_worker.bundle(cfg,ws)
    path.parent.mkdir(parents=True)
    path.write_bytes(raw)
    now=datetime.now(timezone.utc)
    with demo.admin() as db:
        setup.activate(db,identity,ws,cfg,sha256(raw).hexdigest(),"fixture",now,now+timedelta(hours=1))
    events=[]
    def mock(req):
        events.append(req.method)
        if req.method=="GET":
            return httpx.Response(200,json=report(251+events.count("POST")))
        data=json.loads(req.content)
        assert data["include_usage"] and data["search_depth"]=="basic" and len(data["include_domains"])==1
        return httpx.Response(200,json=dict(usage=dict(credits=1),results=[]))
    def client():
        p=Tavily("synthetic",transport=httpx.MockTransport(mock),metered=True)
        p.pilot_run=p.controlled=run
        return p
    def launch(c=cfg,request=None):
        return lead_permit.launch(ws,campaign,c,request or uuid4())
    def denied():
        with pytest.raises(Problem):
            launch()
        with pytest.raises(Gap):
            lead_retry.serve(client(),ws,run,True)
        assert not events
    os.environ.pop("BB_CONTROLLED_ORDER",None)
    denied()
    os.environ["BB_CONTROLLED_ORDER"]=str(uuid4())
    denied()
    os.environ["BB_CONTROLLED_ORDER"]=str(run)
    path.write_bytes(raw.replace(b"fixture0",b"fixture7"))
    denied()
    path.write_bytes(raw)
    with patch.object(store,"PORT",54322):
        denied()
    with demo.admin() as db:
        db.execute("update engine_grants set expires=now()-interval '1 minute'")
    denied()
    with demo.admin() as db:
        db.execute("update engine_grants set expires=(select deadline from engine_pilot)")
    print("Default offline, wrong order, employer, database and expiry blocked with zero HTTP.")
    if full:
        from threading import Event
        from app.research import lead_rank
        # The second database contains only synthetic primary sources, no historical identities.
        for n,r in enumerate(employers):
            page=dict(demo.records(cfg.city)[0],url="https://"+r["domain"]+"/team")
            page["text"]=page["text"].replace("haben wir keine Kantine","gibt es Teams")
            r["seeds"]=[page]
        raw=lead_worker.focus_bytes(cfg,ws,employers)
        path.write_bytes(raw)
        digest=sha256(raw).hexdigest()
        with demo.admin() as db:
            db.execute("update engine_pilot set packet=%s",(digest,))
            db.execute("update engine_grants set operations[4]=%s",("focus="+digest,))
        started=Event()
        def service(req):
            if req.method=="GET":
                return httpx.Response(200,json=report(251+len(events)))
            events.append(req.method)
            data=json.loads(req.content)
            if "query" in data:
                resp=dict(url="https://"+data["include_domains"][0]+"/lunch",content="Kantine")
            else:
                resp=dict(url=data["urls"][0],raw_content="Am Standort Bremen betreiben wir eine Kantine.")
            return httpx.Response(200,json=dict(usage=dict(credits=1),results=[resp]))
        p=Tavily("synthetic",transport=httpx.MockTransport(service),metered=True)
        old=lead_retry.mark
        def ready(*args):
            old(*args)
            started.set()
        from types import SimpleNamespace
        with patch.object(lead_retry,"mark",ready),patch.object(lead_worker,"time",SimpleNamespace(sleep=lambda _:None)):
            with ThreadPoolExecutor(max_workers=1) as pool:
                worker=pool.submit(lead_retry.serve,p,ws,run)
                if not started.wait(5):
                    worker.result(timeout=3)
                launch()
                worker.result(timeout=100)
        data=api.read(ws,campaign,run)
        assert data["engine"]["closed"] and len(data["engine"]["rows"])==5 and len(events)>0
        assert data["controlled"]["spent"]==len(events)
        assert all(not r["errors"] for r in data["engine"]["rows"]), [(r["errors"],r["missing"],r["attempted"]) for r in data["engine"]["rows"]]
        assert all(r["fields"]["canteen"]["status"]=="Verified" for r in data["engine"]["rows"])
        assert len(lead_rank.export(data["engine"]["rows"]))>1000
        print("Full mock worker, five persisted profiles, close and export passed.")
        p.client.close()
        return
    p=client()
    lead_retry.serve(p,ws,run,True)
    with pytest.raises(Problem):
        launch()
    lead_retry.mark(ws,run,"ready")
    current=api.read(ws,campaign,None)
    assert current["controlled"]["ready"] and len(current["permits"])==1
    for changes in (dict(city="Bonn"),dict(target=4),dict(limit=24),dict(grant_id=str(uuid4()))):
        with pytest.raises(Problem):
            launch(cfg.model_copy(update=changes))
    assert events==["GET"]
    req=uuid4()
    with ThreadPoolExecutor(max_workers=2) as threads:
        assert list(threads.map(lambda _:launch(request=req),range(2)))==[run,run]
    with pytest.raises(Problem):
        launch()
    assert not lead_worker.step(run)
    assert lead_worker.step(run,p)
    jobs=[store.claim(only=run,engine=True,live=True) for i in range(5)]
    for job in jobs:
        job.update(operator_run=True,ceiling=5)
    print("Heartbeat, exact config, reader preflight and idempotent dashboard launch passed.")
    def call(job,n,provider=p):
        row=next(r for r in employers if r["id"]==job["unit"])
        query=lead_worker.targeted(cfg,row,["canteen","workforce","buyer","timing"][n//2],n%2)
        return provider.request(job,"search",{"query":query})
    with pytest.raises(Gap):
        p.request(jobs[0],"extract",{"urls":["https://elsewhere.de/test"]})
    with pytest.raises(Gap):
        p.request(jobs[0],"search",{"query":"outside"})
    call(jobs[0],0)
    p.client.close()
    q=client()
    lead_retry.serve(q,ws,run,True)
    lead_retry.mark(ws,run,"ready")
    call(jobs[0],0,q)
    assert events.count("POST")==1
    for j in jobs:
        for i in range(4):
            call(j,i,q)
    print("Restart, cache, domain scope and measured operation persistence passed.")
    def race(n):
        try:
            call(jobs[n%5],4+n//5,q)
            return True
        except Gap:
            return False
    for round_no in range(6):
        with ThreadPoolExecutor(max_workers=4) as threads:
            list(threads.map(race,range(10)))
        if events.count("POST")==25:
            break
    assert events.count("POST")==25
    with store.tx(ws,worker=True) as db:
        assert lead_retry.totals(db,lead_permit.get(db,run))==(25,25)
        assert db.execute("select count(*) n from engine_calls").fetchone()["n"]==25
        assert db.execute("select max((profile->>'reserved')::int) n from companies").fetchone()["n"]==5
    with pytest.raises(Gap):
        lead_permit_gap(jobs[0])
    with demo.admin() as db:
        db.execute("update usage set status='uncertain',measured=null where id=(select max(id) from usage)")
    with pytest.raises(Gap):
        lead_retry.serve(client(),ws,run,True)
    print("Contended final tickets capped at 25, five per employer, unresolved restart blocked.")
    q.client.close()


def lead_permit_gap(job):
    with store.tx(job["workspace"],worker=True) as db:
        lead_permit.ticket(db,job,"search")


if __name__=="__main__":
    with isolated() as identifier:
        scenario(identifier,full="--full" in sys.argv)
