"""Artificial workplaces in disposable journals. No provider, outreach or real evidence writes."""
from copy import deepcopy
import json
from uuid import uuid4

import pytest

from app.campaign import Session, Campaign, Change, PERSONAS
from app.core import Problem
from tools import campaigns, city_records, municipalities as geo, order95, discovery951 as worker, targeting as t
from tests.test_targets95 import observation


@pytest.mark.parametrize("value,city",[("  MÜNCHEN ","Munich"),("Muenchen","Munich"),("Nürnberg","Nuremberg"),
    ("Nuernberg","Nuremberg"),(" KÖLN ","Cologne"),("dusseldorf","Düsseldorf"),("duesseldorf","Düsseldorf"),
    ("Stuttgart","Stuttgart"),("Cottbus","Cottbus"),("Mannheim","Mannheim"),("Bremen","Bremen"),
    ("Frankfurt   am Main","Frankfurt am Main")])
def test_canonical(value,city):
    market=geo.resolve(value)
    assert market==geo.resolve(city)
    assert market["country"]=="DE" and len(market["ags"])==8 and market["state"]


@pytest.mark.parametrize("city",["Atlantis","Frankfurt","Fürth","Paris","Vancouver","<script>",""])
def test_unresolved(city):
    with pytest.raises(Problem):geo.resolve(city)


def test_offline_failure_does_not_hide_inventory(monkeypatch):
    def offline():raise OSError()
    monkeypatch.setattr(geo,"catalogue",offline)
    with pytest.raises(Problem) as e:geo.resolve("Munich")
    assert e.value.status==503
    demo=list(t.practice_rows("Munich"))
    assert len(city_records.inventory(demo,{},"none","Munich"))==5


def test_binding_and_queries():
    p=dict(t.defaults("Stuttgart",PERSONAS[1]),industries=["Manufacturing"],minimum=110,maximum=320)
    o=order95.plan("synthetic",p,dict(language="de+en",purpose="Discovery",minutes=10,target=3,cap=15),0,"demo")
    worker.eligible(o,15)
    assert all("Stuttgart" in q and "110–320" in q and "HR / People" in q for q in o["queries"])
    assert "Industrie" in o["queries"][0] and "manufacturing" in o["queries"][1]
    forged=deepcopy(o)
    forged["municipality"]["ags"]="00000000"
    with pytest.raises(worker.Halt):worker.eligible(forged,15)
    with pytest.raises(Problem):order95.plan("synthetic",dict(p,area="Approved area"),o,0,"demo")


def test_three_then_eight_and_restart(tmp_path,monkeypatch):
    # Simulate protected storage only inside this test's temporary directory.
    ws=str(uuid4())
    monkeypatch.setattr(worker,"HOME",tmp_path)
    monkeypatch.setattr(worker,"load",lambda path:json.loads(path.read_text(encoding="utf-8")))
    monkeypatch.setattr(campaigns,"write_private",lambda path,payload:path.write_bytes(payload))
    monkeypatch.setattr(campaigns,"dpapi",lambda b:b)
    monkeypatch.setattr(campaigns.Campaigns,"path",lambda self,ws:tmp_path/ws)
    monkeypatch.setattr(t,"publication",lambda ws,city:([],"test-"+city))
    p=t.defaults("Stuttgart",PERSONAS[1])
    c=campaigns.Campaigns()
    db=c.read(ws)
    c.activate(db,p)
    rows=list(t.practice_rows(p["city"]))[:3]
    rows[2]["fields"].pop("buyer")
    for row in rows:
        row["missing"]=[k for k in t.REQUIRED if k not in row["fields"]]
    def collect(db,records):
        o=order95.plan(ws,p,dict(target=3,purpose="Discovery",minutes=10,cap=15,language="de+en"),0,"mock")
        o.update(epoch=db["epoch"],authorize=dict(seal="fixture"))
        db["orders"].append(o)
        worker.path(o).write_text(json.dumps(dict(binding=worker.binding(o),state="Completed",token="fixture",evidence=records)),encoding="utf-8")
        c.save(db)
    collect(db,rows)
    s=Session(workspace=ws,campaign=Campaign(city=p["city"],persona=p["persona"]))
    view=lambda:c.handle(s,{})
    def action(op,**kw):
        current=view()
        return c.handle(s,dict(action=op,revision=current["revision"],serial=current["serial"],**kw))
    first=view()
    assert first["metrics"]["total"]==3 and first["metrics"]["ready"]==1 and first["metrics"]["qualified"]==0
    by_name={r["company"]:r for r in first["rows"]}
    assert "buyer" in by_name["Orbit Demo GmbH"]["gaps"]
    a=by_name["Atlas Demo GmbH"]
    assert "canteen" in a["gaps"]
    action("verify",id=a["id"],binding=a["binding"],evidence=observation())
    b=by_name["Example Logistics Demo GmbH"]
    for n,op in enumerate(("prepare","review","approve")):
        action(op,id=b["id"],binding=b["binding"],version=n,confirm=True)
    assert view()["metrics"]["approved"]==1
    db=c.read(ws)
    extra=[]
    for i in range(5):
        row=deepcopy(rows[1])
        row.update(id=f"fixture-{i}",company=f"Testwerk {i} GmbH")
        row["fields"]["address"]["value"]=f"Demoallee {i+10}, Stuttgart"
        extra.append(row)
    collect(db,extra[:3])
    collect(db,extra[3:]+[rows[0]])
    assert view()["metrics"]["total"]==8
    for city in ("Munich","Leipzig","Hamburg","Nuremberg","Stuttgart"):
        c.switch(s,Change(city=city,persona=PERSONAS[1],revision=s.campaign.revision))
        assert view()["metrics"]["total"]==(8 if city=="Stuttgart" else 0)
    c=campaigns.Campaigns()
    assert view()["metrics"]["approved"]==1
    assert len(action("detail",id=b["id"])["detail"]["versions"][-1]["messages"])==6
    detail=action("detail",id=a["id"])["detail"]
    assert len(detail["observations"])==2 and len(detail["events"])==1
    assert view()["metrics"]["qualified"]==0
    assert not c.read(str(uuid4()))["orders"]


def test_two_addresses_and_repeat():
    one=list(t.practice_rows("Stuttgart"))[1]
    other=deepcopy(one)
    other["fields"]["address"]["value"]="Andere Strasse 28, Stuttgart"
    rows=city_records.combine([],[("a","today",[one,other]),("b","today",[one])],"Stuttgart")
    assert len(rows)==2 and len({r["id"] for r in rows})==2
    assert len(rows[0]["observations952"])==2


def test_city_in_street_is_not_an_operating_address():
    p=t.defaults("Munich",PERSONAS[0])
    with pytest.raises(Problem):
        t.verify(observation(field="address",value="Munich Platz 4, 70173 Stuttgart"),p,"operator",{})
    t.verify(observation(field="address",value="Demoweg 4, 80331 München"),p,"operator",{})


def test_repeat_keeps_source_identity_and_treats_alias_as_same_address():
    one=list(t.practice_rows("Munich"))[1]
    one.update(publication_digest="original")
    other=deepcopy(one)
    other["fields"]["address"]["value"]=one["fields"]["address"]["value"].replace("Munich","München")
    result=city_records.combine([one],[("repeat","today",[other])],"Munich")
    assert len(result)==1
    assert result[0]["publication_digest"]=="original" and result[0]["observation_digest"]
    assert result[0]["fields"]["address"]["status"]=="Verified"


def test_saved_markets_stay_accessible_when_directory_is_missing(monkeypatch):
    s=Session(workspace=str(uuid4()),campaign=Campaign(city="Munich",persona=PERSONAS[0]))
    c=campaigns.Campaigns()
    db=c.read(s.workspace)
    c.activate(db,t.defaults("Munich"))
    monkeypatch.setattr(c,"read",lambda ws:db)
    monkeypatch.setattr(c,"save",lambda data:None)
    def offline():raise OSError()
    monkeypatch.setattr(geo,"catalogue",offline)
    c.switch(s,Change(city="Nuremberg",persona=PERSONAS[0],revision=s.campaign.revision))
    assert db["active"]["city"]=="Nuremberg"
    with pytest.raises(Problem):c.switch(s,Change(city="Atlantis",persona=PERSONAS[0],revision=s.campaign.revision))

