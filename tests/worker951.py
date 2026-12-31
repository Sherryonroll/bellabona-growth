"""A disposable, offline operator. No production path, credential, provider or grant."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import time

import httpx
from tools.unified import configure
from tools.showcase import main


def exercise(c):
    from tools import discovery951 as d, campaigns
    count=0
    city=os.getenv("GROWTH_TEST_CITY","Hamburg")
    assert city in ("Stuttgart","Hamburg")
    def reply(request):
        nonlocal count
        if request.method=="GET":
            return httpx.Response(200,json=dict(account=dict(current_plan="Researcher",plan_limit=1000,
                plan_usage=749+count,paygo_usage=0,paygo_limit=None),key=dict(usage=746+count,limit=None)))
        count+=1
        time.sleep(0.7)
        text="Atlasdemo GmbH Software Standort Hamburg, Demoallee 11, 20095 Hamburg. Am Standort Hamburg arbeiten 250 Mitarbeiter."
        if city=="Stuttgart":text=text.replace("Hamburg","Stuttgart").replace("20095","70173")
        return httpx.Response(200,json=dict(usage=dict(credits=1),results=[dict(title="Atlasdemo GmbH",
            url="https://atlasdemo.de/impressum",content=text,raw_content=text)]))
    ws=str(d.lead_pilot.workspace())
    while True:
        order=campaigns.current_order(c.read(ws))
        if order:
            assert order["profile"]["city"]==city
            if os.getenv("GROWTH_TEST_THREE")=="1":
                # Stand in for a completed extraction. Storage, scope and UI use the real local path.
                from tools import targeting as t
                records=list(t.practice_rows(city))[:3]
                records[2]["fields"].pop("buyer")
                for row in records:
                    row["fields"]["address"]["value"]=row["fields"]["address"]["value"].replace(", Stuttgart",", 70173 Stuttgart")
                    row.update(rank=None,missing=[k for k in t.REQUIRED if k not in row["fields"]])
                db=c.read(ws)
                db["orders"][-1]["authorize"]=dict(seal="fixture")
                d.save(d.path(order),dict(binding=d.binding(order),token="fixture",state="Completed",seen=time.time(),
                    evidence=records,results=[],added=3,screened=3,duplicates=0,rejected=0,repeatHits=0,reserved=0,spent=0))
                c.save(db)
                return
            with d.Tavily("fixture",transport=httpx.MockTransport(reply),metered=True).client as client:
                worker=d.Attended(order,lambda:c.read(ws),client,(435,435),dict(tickets=[],used={}))
                worker.job["approved"]=worker.meter()
                d.eligible(order,worker.job["approved"])
                worker.wait()
                assert count==worker.job["spent"]
            return
        time.sleep(.2)


if __name__=="__main__":
    assert os.environ["GROWTH_ISOLATED_TEST"]=="1"
    if os.getenv("GROWTH_TEST_HOTFIX")=="1":
        from tests.discovery_hotfix import main as run_hotfix
        run_hotfix()
        raise SystemExit
    configure()
    from tools import discovery951 as d, campaigns
    with TemporaryDirectory() as directory:
        d.HOME=Path(directory).resolve()
        d.JOURNAL=d.HOME/"test.dpapi"
        def init(c):
            original(c)
            c.path=lambda ws:d.HOME/(campaigns.key(ws)+".dpapi")
            c.test=""
            Thread(target=exercise,args=(c,),daemon=True).start()
        original=campaigns.Campaigns.__init__
        campaigns.Campaigns.__init__=init
        main("unified")
