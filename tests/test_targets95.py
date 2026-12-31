from app.campaign import PERSONAS
from tools import targeting as t
from tools.campaigns import draft_step, rank
from copy import deepcopy
from datetime import date
import pytest
from app.core import Problem


def demo():
    return t.defaults("Nuremberg",PERSONAS[1],True),list(t.practice_rows("Nuremberg"))


def observation(**patch):
    return dict(dict(field="canteen",source=t.SOURCES[3],reference="Demo file 05",scope="Workplace",
        excerpt="Fictional employer confirmed no canteen at this site.",date=str(date.today()),notes="",
        reason="Written site confirmation"),**dict({"value":"Confirmed absence"},**patch))


def test_scenarios():
    p,rows=demo()
    a,b,c,d,e=rows
    before=t.evaluate(a,p,[])
    event=t.verify(observation(),p,"operator",t.effective(a,[]))
    after=t.evaluate(a,p,[event])
    assert not before["ready"] and after["ready"] and after["score"]>before["score"]
    assert t.evaluate(b,p,[])["ready"] and not t.evaluate(b,p,[])["qualified"]
    assert t.evaluate(c,p,[])["ready"]
    assert t.evaluate(d,p,[event])["status"]=="Suppressed"
    assert not t.evaluate(e,p,[])["ready"]
    change=t.verify(observation(),p,"operator",t.effective(e,[]))
    assert t.evaluate(e,p,[change])["conflicts"]==["canteen"]
    fix=t.verify(observation(resolve=True,reason="New written site evidence supersedes the older source."),p,"operator",t.effective(e,[change]))
    assert t.evaluate(e,p,[change,fix])["ready"]


@pytest.mark.parametrize("index",[1,2])
def test_review(index):
    p,rows=demo()
    row=rows[index]
    lead=t.evaluate(row,p,[])
    versions=[]
    def step(op,binding="current"):
        draft_step(op,dict(confirm=True,version=len(versions)),p,lead,t.effective(row,[]),versions,binding,"operator")
    step("prepare")
    assert not any(versions[-1]["issues"]),versions[-1]["issues"]
    assert ("night shift" in versions[-1]["messages"][0]["body_en"])==(index==2)
    with pytest.raises(Problem):step("approve")
    step("review")
    with pytest.raises(Problem):step("approve","new")
    step("approve")
    assert versions[-1]["status"]=="Approved"


def test_criteria():
    p,rows=demo()
    p["minimum"]=300
    p["industries"]=["Manufacturing","Logistics"]
    assert [r["id"] for r in rows if t.evaluate(r,p,[])["bucket"]=="Match"]==["B","C"]
    p["weights"]["timing"]=0
    with pytest.raises(Problem):t.profile(p)
    p["weights"]["workforce"]=35
    assert t.profile(p)["weights"]["workforce"]==35
    assert t.evaluate(rows[2],p,[])["score"]!=t.evaluate(rows[2],demo()[0],[])["score"]
    with pytest.raises(Problem):t.verify(observation(excerpt="yes"),p,"operator",{})



def test_unknown_is_not_absence_and_partial_is_not_sufficient():
    p,rows=demo()
    p.update(canteen="Confirmed absence",excludeFull=True)
    assert t.evaluate(rows[0],p,[])["bucket"]=="Research"
    p.update(unknown="Strict")
    assert t.evaluate(rows[0],p,[])["bucket"]=="Excluded"
    p.update(canteen="Any")
    assert t.evaluate(rows[2],p,[])["ready"]
    rows[2]["fields"]["canteen"]["value"]="Sufficient coverage"
    assert t.evaluate(rows[2],p,[])["bucket"]=="Excluded"
    row=deepcopy(rows[1])
    row["fields"].pop("workforce")
    row["fields"]["global"]=t.fact(900,"report","global total")
    assert not t.evaluate(row,p,[])["ready"]
    assert t.evaluate(row,p,[])["staff"] is None


def test_restrictions_and_discovery():
    p,rows=demo()
    a=rows[0]
    lead=t.evaluate(a,p,[])
    fields=t.effective(a,[])
    v=[]
    draft_step("prepare",{},p,lead,fields,v,"binding","operator")
    assert v[-1]["status"]=="Discovery draft"
    assert not any(v[-1]["issues"])
    with pytest.raises(Problem):draft_step("review",dict(version=1),p,lead,fields,v,"binding","op")
    for flag in ("refused","suppressed","ambiguous","consent_withdrawn","identity_conflict","restricted"):
        assert not t.evaluate(dict(rows[1],**{flag:True}),p,[])["ready"]


def test_extra_hold_survives_verification():
    p,rows=demo()
    a=rows[0]
    a["fields"].pop("attendance")
    e=t.verify(observation(),p,"operator",t.effective(a,[]))
    result=t.evaluate(a,p,[e])
    assert "canteen" not in result["gaps"] and not result["ready"]
    assert "Verify regular attendance" in result["holds"]
    with pytest.raises(Problem):t.verify(observation(date="2099-12-01"),p,"operator",{})
    with pytest.raises(Problem):t.verify(observation(excerpt="The business exists in this country only."),p,"operator",{})


def test_sealed_plan_scope():
    from tools.order95 import matches
    from app.research import area_control
    from uuid import uuid4
    cfg=area_control.config("E",uuid4(),pool=10)
    p=t.defaults("Leipzig")
    order=dict(profile=p,target=10,area=["Leipzig"],cap=40,language="de+en",minutes=10,purpose="Discovery")
    assert matches(cfg,order,500,40)
    for seconds,credit in [(0,40),(601,40),(100,39)]:
        assert not matches(cfg,order,seconds,credit)
    for patch in (dict(cap=15),dict(target=5),dict(purpose="Refresh"),dict(profile=dict(p,practice=True)),
                  dict(profile=dict(p,city="Hamburg")),dict(profile=dict(p,industries=["Technology"]))):
        assert not matches(cfg,dict(order,**patch),500,40)



def test_matching_order_reaches_only_the_granted_worker(monkeypatch):
    from app.campaign import Session,Campaign
    from app.research import area_control,lead_pilot,lead_permit,store
    from tools.order95 import handoff
    from unittest.mock import Mock,MagicMock
    from uuid import uuid4
    from datetime import datetime,timezone,timedelta
    ws,run=uuid4(),uuid4()
    s=Session(workspace=str(ws),campaign=Campaign(city="Leipzig",persona=PERSONAS[0]))
    cfg=area_control.config("E",run,pool=10)
    plan=dict(id=str(uuid4()),profile=t.defaults("Leipzig"),target=10,area=["Leipzig"],cap=40,
              language="de+en",minutes=10,purpose="Discovery")
    tx=MagicMock()
    db=tx.__enter__.return_value
    db.execute.return_value.fetchone.return_value=None
    monkeypatch.setattr(store,"tx",lambda workspace:tx)
    monkeypatch.setattr(lead_pilot,"selected",lambda:run)
    monkeypatch.setattr(lead_pilot,"status",lambda db,c:dict(ready=True,available=40))
    grant=dict(workspace=ws,controlled=dict(config=cfg.model_dump()),expires=datetime.now(timezone.utc)+timedelta(minutes=5))
    monkeypatch.setattr(lead_permit,"get",lambda db,run:grant)
    monkeypatch.setattr(lead_permit,"allowed",lambda *a:True)
    launch=Mock()
    monkeypatch.setattr(lead_permit,"launch",launch)
    permit=handoff(s,plan,"inspect")
    with pytest.raises(Problem):handoff(s,plan,"authorize","wrong")
    launch.assert_not_called()
    handoff(s,plan,"authorize",permit["token"])
    launch.assert_called_once()
    assert launch.call_args.args[2]==cfg
    monkeypatch.setattr(lead_permit,"allowed",lambda *a:False)
    with pytest.raises(Problem):handoff(s,plan,"authorize",permit["token"])
    assert launch.call_count==1


def test_held_unknown_and_research_can_never_claim_qualification():
    p,rows=demo()
    row=deepcopy(rows[0])
    row["fields"]["interest"]=t.fact("Expressed interest","fictional report","Fictional intent")
    assert not t.evaluate(row,p,[])["qualified"]
    row["fields"]["workforce"].update(status="Supported estimate")
    p.update(unknown="Strict")
    assert t.evaluate(row,p,[])["bucket"]=="Excluded"
    p.update(unknown="Research",persona=PERSONAS[0],roleMatch=True)
    assert t.evaluate(row,p,[])["bucket"]=="Excluded"

