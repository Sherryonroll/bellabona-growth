"""Disposable rehearsal for programme orders. No real network, data or credentials."""
from tests.lead_retry_stage import isolated
from datetime import datetime,timezone,timedelta
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
import os,json
from unittest.mock import patch
import httpx
import pytest
from app.campaign import Campaign
from app.research import area_control as prog, regional, lead_worker, lead_pilot, lead_permit, store, api
from app.research.provider import Tavily,Gap
from tools import lead_program as prior, area_program as issuance, lead_demo as demo
from tests.test_lead_city import sample


def run_test():
    with isolated() as identity:
        prior.schema()
        issuance.schema()
        ws=lead_pilot.workspace()
        old=uuid4()
        end=datetime.now(timezone.utc)+timedelta(hours=1)
        with demo.admin() as db:
            db.execute("""insert into engine_grants(id,workspace,city,persona,provider,operations,ceiling,reserved,max_target,expires,closed)
                 values(%s,%s,'Bremen','Office Manager','tavily','{}',25,22,5,%s,true)""",(old,ws,end))
            db.execute("""insert into engine_pilot(workspace,id,policy,identity,config,packet,source,billing_confirmed,deadline,state)
               values(%s,%s,'8.2B.1',%s,'{}','test','test',now(),%s,'closed')""",(ws,old,identity,end))
            db.execute("""insert into runs(id,workspace,request,campaign,revision,config,state)
               values(%s,%s,%s,'a','a','{}','completed')""",(old,ws,uuid4()))
            db.execute("""insert into usage(run,digest,attempt,endpoint,status,measured)
                select %s,n::text,1,'search','ok',(n<=18)::int from generate_series(1,22) n""",(old,))
            city=prior.install(db,"A",ws,"fixture",end,None)
            db.execute("update engine_grants set reserved=45,closed=true where id=%s",(city,))
            db.execute("update city_orders set state='closed' where id=%s",(city,))
            db.execute("""insert into runs(id,workspace,request,campaign,revision,config,state)
               values(%s,%s,%s,'b','b','{}','cancelled')""",(city,ws,uuid4()))
            db.execute("""insert into usage(run,digest,attempt,endpoint,status,measured)
                select %s,n::text,1,'search','ok',1 from generate_series(1,45) n""",(city,))
            run=issuance.install(db,"A",ws,"fixture",end,None)
        os.environ["BB_CONTROLLED_ORDER"]=str(run)
        cfg=prog.config("A",run)
        campaign=Campaign(city=cfg.city,persona=cfg.persona)
        def launch():
            return lead_permit.launch(ws,campaign,cfg,request)
        request=uuid4()
        from app.core import Problem
        with pytest.raises(Problem):launch()
        count=0
        def handler(req):
            nonlocal count
            if req.method=="GET":
                return httpx.Response(200,json=sample(314+count))
            d=json.loads(req.content)
            assert d['include_usage']
            depth=d.get("search_depth",d.get("extract_depth"))
            cost=2 if depth=="advanced" else 1
            count+=cost
            v= "Musterwerk GmbH · Büro Nürnberg · Teststraße 4, 90402 Nürnberg · Branche: Maschinenbau. Am Standort Nürnberg arbeiten 300 Beschäftigte."
            return httpx.Response(200,json=dict(usage=dict(credits=cost),results=[dict(title="Musterwerk GmbH Standort Nürnberg",
                url="https://musterwerk.de/standort",content=v,raw_content=v)]))
        client=Tavily("test",transport=httpx.MockTransport(handler),metered=True)
        client.phase="A"
        client.pilot_run=client.controlled=run
        prog.probe(client,ws,run)
        prog.mark(ws,run,"ready")
        assert api.read(ws,campaign)["controlled"]["ready"]
        assert launch()==launch()==run
        with patch.object(regional,"provenance",lambda ws:([],[],set(),set())),patch.object(prog.time,"sleep",lambda s:None):
            while lead_worker.step(run,client):pass
        view=api.read(ws,campaign,run)
        assert count>0 and view["engine"]["rows"] and view["engine"]["rows"][0]["local"],(count,view['jobs'])
        final=prog.probe(client,ws,run)
        assert final["spent"]==count==final["settled"]
        print("Offline request path, full search text, ranking and billing passed",count,flush=True)
        # Continue four successive orders through the same grant, worker and export path.
        prog.mark(ws,run,"closed","Simulated closure",True)
        for phase in "BCDE":
            gate=issuance.assess(phase,"fixture",ws)
            assert gate["approved"]
            with demo.admin() as db:
                run=issuance.install(db,phase,ws,"fixture",end,gate)
            os.environ["BB_CONTROLLED_ORDER"]=str(run)
            cfg=prog.config(phase,run,gate["prior"] if phase!="E" else None)
            request=uuid4()
            campaign=Campaign(city=cfg.city,persona=cfg.persona)
            client.phase=phase
            client.pilot_run=client.controlled=run
            if phase=="E":
                # The mock's only employer is already in the first city. Reuse must yield no results.
                break
            prog.probe(client,ws,run)
            prog.mark(ws,run,"ready")
            assert launch()==run
            with patch.object(regional,"provenance",lambda ws:([],[],set(),set())),patch.object(prog.time,"sleep",lambda s:None):
                while lead_worker.step(run,client):pass
            final=prog.probe(client,ws,run)
            assert final["spent"]==count
            review=api.read(ws,campaign,run)
            assert review["engine"]["rows"][0]["local"] and review["run"]["state"] in ("review","completed","partial")
            prog.mark(ws,run,"closed","Fixture ended",True)
        assert cfg.scope=="core" and cfg.city=="Leipzig" and not cfg.plan.source
        prog.probe(client,ws,run)
        prog.mark(ws,run,"ready")
        assert launch()==run
        with patch.object(regional,"provenance",lambda ws:([],[],set(),set())),patch.object(prog.time,"sleep",lambda s:None):
            while lead_worker.step(run,client):pass
        assert api.read(ws,campaign,run)["engine"]["rows"]==[]
        print("Prior-phase gates, B/C/D continuity and separate E city verified",flush=True)
        with store.tx(ws,worker=True) as db:
            already=prog.totals(db)[run]["held"]
        def contend(i):
            try:
                with store.tx(ws,worker=True) as db:
                    job=dict(run=run,workspace=ws,config=cfg.model_dump(),charge=2)
                    lead_permit.ticket(db,job,"search")
                return 2
            except Gap:
                return 0
        with ThreadPoolExecutor(4) as executor:
            total=sum(executor.map(contend,range(60)))
        assert 39<=total+already<=40
        with store.tx(ws,worker=True) as db:
            with pytest.raises(Gap):prog.totals(db)
        print("Concurrent two-unit limit, reservation mismatch and duplicate launch passed",total+already)


if __name__=="__main__":
    run_test()
