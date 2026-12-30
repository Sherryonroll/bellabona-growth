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
from app.research import lead_program as prog, lead_city, lead_worker, lead_pilot, lead_permit, store, api
from app.research.provider import Tavily,Gap
from tools import lead_program as issuance, lead_demo as demo
from tests.test_lead_city import sample


def run_test():
    with isolated() as identity:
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
                return httpx.Response(200,json=sample(269+count))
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
        with patch.object(lead_city,"prior_profiles",lambda ws:[]),patch.object(prog.time,"sleep",lambda s:None):
            while lead_worker.step(run,client):pass
        view=api.read(ws,campaign,run)
        assert count>0 and view["engine"]["rows"] and view["engine"]["rows"][0]["local"],(count,view['jobs'])
        final=prog.probe(client,ws,run)
        assert final["spent"]==count==final["settled"]
        print("Offline request path, full search text, ranking and billing passed",count,flush=True)
        def contend(i):
            try:
                with store.tx(ws,worker=True) as db:
                    job=dict(run=run,workspace=ws,config=cfg.model_dump(),charge=2)
                    lead_permit.ticket(db,job,"search")
                return 2
            except Gap:
                return 0
        with ThreadPoolExecutor(4) as executor:
            total=sum(executor.map(contend,range(40)))
        assert 74<=total+count<=75
        with store.tx(ws,worker=True) as db:
            with pytest.raises(Gap):prog.totals(db)
        print("Concurrent two-unit limit, reservation mismatch and duplicate launch passed",total+count)


if __name__=="__main__":
    run_test()
