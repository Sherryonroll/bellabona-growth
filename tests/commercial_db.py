"""Serial synthetic stage setup, allocation race and browser demo. Never uses the live DB."""
import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

if __name__=="__main__":
    os.environ["BB_RESEARCH_STAGE"]="1"

from app.campaign import Campaign
from app.research import store, api, exports, pilot
from tools.research_db import sql
from tests.test_commercial import config, fixture


def exercise():
    assert store.DB=="bb_s3_stage"
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    run=store.start(ws,"race","test",config(),uuid4())
    sql(store.DB,f"update research.pilot set run='{run}', ceiling=3,reserved=0,closed=false")
    def attempt(target):
        try:
            with store.tx(worker=True) as db:
                pilot.ticket(db,target)
            return True
        except pilot.Gap:
            return False
    assert not attempt(uuid4())
    with ThreadPoolExecutor(5) as pool:
        assert sum(pool.map(attempt,[run]*9))==3
    store.control(ws,run,"cancel")
    sql(store.DB,"update research.pilot set closed=true")
    assert not attempt(run)
    for city,names in [("Leipzig",["Testwiese"]),("Nürnberg",["Testlicht","Demohaus","Testgarten","Beispielwerk"])]:
        cfg=config(city,target=len(names))
        run=store.start(ws,city,"demo",cfg,uuid4())
        rows=[fixture(city,n,"45" if i==2 else str(85+i*50)) for i,n in enumerate(names)]
        if city=="Nürnberg":
            doc=rows[-1]["document"]
            doc["claims"]=[c for c in doc["claims"] if c["field"] in ("address","legal","local","industry")]
            from app.research.evidence import evaluate
            demo=rows[1]
            profile=dict(name=demo["name"],id=demo["domain"],seeds=[])
            source=dict(demo["document"]["pages"][0],url="https://"+demo["domain"]+"/team",
                        text="Lea Testfrau • Gruppenleiter Verwaltung/Personal • Team")
            demo["document"]["claims"].extend(evaluate(profile,[source],cfg)["claims"])
        profiles=[dict(id=r["domain"],name=r["name"],domain_basis=r["domain_basis"],seeds=[]) for r in rows]
        store.finish(store.claim(only=run),"completed",profiles=profiles)
        for _ in rows:
            job=store.claim(only=run)
            doc=next(r["document"] for r in rows if r["domain"]==job["unit"])
            # Keep the original synthetic browser fixture available for a separately seeded replay.
            doc.pop("extraction",None)
            store.finish(job,"completed",document=doc)
        camp=Campaign(city=city,persona=cfg.persona)
        assert not api.read(uuid4(),camp,run)["rows"]
        data=api.read(ws,camp,run)
        assert len(data["rows"])==len(rows)
        if city=="Nürnberg":
            assert not api.read(ws,Campaign(city="Leipzig",persona=cfg.persona),run)["rows"]
            assert not api.read(ws,Campaign(city=city,persona="Procurement"),run)["rows"]
            assert b"Testwiese" not in exports.export(data,"all")
            assert data["ranking"]["eligible"]==2
            assert b"Testgarten" not in exports.export(data,"top")
    print("PASS single-run pilot lock, concurrency, site and persona isolation, independent CSVs")


if __name__=="__main__":
    exercise()
