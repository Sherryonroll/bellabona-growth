"""Only after commercial_db, in disposable local staging."""
import os
from uuid import uuid4

if __name__=="__main__":
    os.environ["BB_RESEARCH_STAGE"]="1"

from app.core import Problem
from app.research import store, review_queue, prospect, assessment
from tools.assessment_db import install


def exercise():
    assert store.DB=="bb_s3_stage"
    install()
    ws=(store.PRIVATE/"operator").read_text().strip()
    with store.tx(ws) as db:
        row=db.execute("select id,config from runs where campaign='Nürnberg' order by created desc limit 1").fetchone()
    run=row["id"]
    company="Testfeld GmbH"
    url="https://testfeld.de/impressum"
    page=dict(url=url,title="Impressum · "+company,source="extract",retrieved="2026-12-28T00:00:00+00:00",
              published=None,text="Testfeld GmbH • Betriebsleitung Werk Süd • Mia Sommer • Betriebsleitung Werk Süd • Kontakt")
    facts=dict(minimum=50,industry=dict(ref="industry",url=url),local=True,resolved=True,
               address=dict(ref="office",url=url),allocated=True,count=110,staff=dict(ref="staff",url=url),basis="Approximate site estimate")
    record=assessment.align(dict(id="S1",name=company,industry="Manufacturing",domain="testfeld.de",facts=facts,
        workplace="Testweg 4, 90411 Nürnberg",scale="About 110 · synthetic",buyer=None,urls=[url],lunch="Internal canteen",
        prospect=prospect.evaluate(facts,prospect.WEIGHTS)),estimate=True,canteen="Present",locality="Nürnberg")
    review_queue.seed(ws,run,[dict(target=company,record=record,pages=[page])])
    with store.tx(str(uuid4())) as db:
        assert review_queue.view(db,run) is None
    def decision(action,edition,**kw):
        return review_queue.Decision(action=action,revision="demo",edition=edition,request=uuid4(),reason="Synthetic source check",**kw)
    replay=decision("replay",0)
    assert review_queue.apply(ws,run,replay)==review_queue.apply(ws,run,replay)==1
    with store.tx(ws) as db:
        first=review_queue.view(db,run)
    assert len(first["queue"])==1 and first["queue"][0]["can_accept"]
    ref=first["queue"][0]["id"]
    for request in [decision("replay",0),decision("accept",1,ref="wrong"),decision("correct",1,ref=ref,choice="unsupported")]:
        try:
            review_queue.apply(ws,run,request)
            raise AssertionError("Invalid decision accepted")
        except Problem:
            pass
    assert review_queue.apply(ws,run,decision("defer",1,ref=ref))==2
    # Synthetic demo bundle is scoped to the exact pre-approval register.
    import json
    from app.research import founder
    sample={key:None for key in founder.COLUMNS}
    sample.update(id="simulation",rank=1,company="Testfeld GmbH · simulation",industry="Manufacturing",
                  workplace=record["workplace"],score=first["records"][0]["prospect"]["score"],
                  stage="Research hold",risk="Break times are unknown.",draft_only=True,qualified=False,
                  research_hold=True,potential=True,assessment_ready=False,completeness=83,
                  components={k:v["points"] for k,v in first["records"][0]["prospect"]["components"].items()},
                  question="Which shifts have access?",signal_detail="No current signal verified.",
                  meals="Canteen reported in this fixture.",method="About 110 at this site · synthetic",
                  rationale="Confirm the branch manager’s remit.",evidence=[dict(url=url,label="Synthetic source",
                  fact="Test site",observed="2026-12-28")])
    folder=store.PRIVATE/"founder"/ws
    folder.mkdir(parents=True,exist_ok=True)
    (folder/(str(run)+".json")).write_text(json.dumps(dict(schema=founder.VERSION,inventory=1,
        workspace=ws,run=str(run),sha256=founder.row_digest([sample]),rows=[sample],
        register_sha256=founder.row_digest(first["records"]))),encoding="utf-8")
    from tests.test_commercial import config, fixture
    cfg=config("Hamburg",target=1)
    second=store.start(ws,"Hamburg","test",cfg,uuid4())
    item=fixture("Hamburg","Testbetrieb")
    profile=dict(id=item["domain"],name=item["name"],domain_basis=item["domain_basis"],seeds=[])
    store.finish(store.claim(only=second),"completed",profiles=[profile])
    store.finish(store.claim(only=second),"completed",document=item["document"])
    with store.tx(ws) as db:
        published=review_queue.view(db,second)
        assert published["records"][0]["id"]==item["domain"] and published["edition"]==1
    print("PASS scoped review, replay, stale edition, unsupported correction, defer and worker publication")


if __name__=="__main__":
    exercise()
