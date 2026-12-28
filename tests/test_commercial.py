from datetime import date
import io
import csv
from copy import deepcopy

import pytest

from app.research import store, pilot, worker, ranking, exports, subjects
from app.research.screening import plan
from app.research.provider import Gap
from app.research.intelligence import workforce, people

DAY=date(2026,12,28)


def config(city="Nuremberg",**kwargs):
    return store.Settings(city=city,persona="Office Manager",commercial=True,locale="de",**kwargs)


def fixture(city="Nürnberg",name="Fiktivlicht",count="85",lunch="keine eigene Kantine"):
    cfg=config(city)
    domain=name.lower()+".de"
    profile=dict(id=domain,name=name+" GmbH",legal=name+" GmbH",seeds=[])
    text=" • ".join([name+" GmbH",f"Teststraße 4, 12345 {city}",
        f"An unserem Standort {city} arbeiten {count} Mitarbeiter.",
        f"In {city} haben wir {lunch}.",f"In {city} arbeiten wir regelmäßig vor Ort.",
        f"In {city} bieten wir einen Essenszuschuss.",f"In {city} montags arbeiten 65 Personen vor Ort.",
        f"In {city} eröffneten wir am 2026-11-12 ein neues Büro.",
        f"In {city} suchen wir Verstärkung. Wir suchen am 2026-12-10 in {city} einen Office Manager.",
        f"In {city} ist unsere Office Managerin: Anna Musterfrau",
        "Wir entwickeln Software."])
    row=dict(url="https://"+domain+"/team",title=name+" GmbH",text=text,
             retrieved="2026-12-28T00:00:00+00:00",source="extract",published=None)
    doc=worker.classify(profile,[row],cfg,None,[])
    return dict(id=1,domain=domain,domain_basis=row["url"],name=name,document=doc)


def view(rows,cfg=None):
    cfg=cfg or config()
    data=dict(rows=deepcopy(rows),synthetic=True,run=dict(id="demo-"+cfg.city,config=cfg.model_dump(),created=str(DAY)))
    ranking.rank(data,DAY)
    return data


def project(row,cfg=None):
    return view([row],cfg)["rows"][0]["commercial"]


def test_workforce_scope():
    a=project(fixture())
    assert a["site"] and a["staff"]["minimum"]==85 and a["staff"]["level"]=="A"
    assert project(fixture(count="49"))["tier"]=="Excluded"
    assert project(fixture(count="50"))["staff"]["minimum"]==50
    for value,level,estimate in [("ca. 85","B",85),("40 bis 80","D",60)]:
        p=project(fixture(count=value))
        assert p["staff"]["level"]==level and p["staff"]["estimate"]==estimate
        assert not p["eligible"]
    c=a["staff"]["source"]
    for change,level in [(dict(field="global"),"E"),(dict(scope="city"),"F"),
                         (dict(status="conflict"),"F"),(dict(published="2023-01-01"),"C"),
                         (dict(report_year=2024,reported=2904,approximate=2904),"C")]:
        w=workforce([dict(c,**change)],DAY)
        assert w["level"]==level and w["minimum"] is None


def test_mixed_and_missing():
    a=project(fixture(lunch="ein Büro"))
    assert not a["eligible"] and a["components"]["need"]["points"]==0
    assert a["components"]["demand"]["points"]==25
    assert project(fixture(lunch="keine eigene Kantine"))["components"]["need"]["points"]==12
    assert not project(fixture(lunch="eine eigene Kantine"))["eligible"]
    assert project(dict(fixture(),ambiguous=True))["site"] is False
    r=fixture()
    r["document"]["claims"]=[]
    assert project(r)["score"]==0


def test_scoring():
    a,b=fixture(),fixture(name="Demohaus")
    x=view([a,b,a])
    assert len(x["rows"])==2 and x["ranking"]["shortfall"]<=10
    assert [r["domain"] for r in x["rows"]]==[r["domain"] for r in view([b,a])["rows"]]
    p=x["rows"][0]["commercial"]
    assert p["components"]["overlap"]["points"]==5
    assert 0<p["score"]<=100
    assert all(c["references"] or not c["points"] for c in p["components"].values())
    changed=view([a,b],config(weights=dict(ranking.POINTS,need=50,demand=0)))
    assert changed["ranking"]["revision"]!=view([a,b])["ranking"]["revision"]
    assert changed["rows"][0]["commercial"]["score"]!=p["score"]
    with pytest.raises(ValueError):
        config(weights={"need":101})


def test_date_and_duplicate():
    r=fixture()
    a=project(r)
    assert a["components"]["timing"]["points"]==15
    for c in list(r["document"]["claims"]):
        if c["field"] in ("move","hiring"):
            r["document"]["claims"].append(dict(c))
    assert project(r)["score"]==a["score"]
    for c in r["document"]["claims"]:
        c.update(event=None if c["field"]=="move" else "2022-01-01",published="2026-12-25")
    assert not project(r)["signals"]


def test_roles():
    c=dict(field="buyer",role="Office Manager",person="Anna Musterfrau",current_role=True,scope="local",
           excerpt="Office Manager",direct=True,status="supported",retrieved=str(DAY),authority="Unconfirmed")
    assert not people([c],"Office Manager",DAY)[0]["confirmed"]
    assert not people([dict(c,role="Recruiter")],"Office Manager",DAY)[0]["candidate"]
    assert not people([dict(c,published="2022-01-01")],"Office Manager",DAY)[0]["candidate"]
    assert not people([c],"Procurement",DAY)[0]["match"]
    assert not people([dict(c,status="review",authority="Documented")],"Office Manager",DAY)[0]["confirmed"]


def test_subjects():
    a=subjects.inspect(dict(url="https://news.example.org/story",title="Nürnberg Nachrichten",
        text="Muttergesellschaft: Beispiel AG • Tochtergesellschaft: Fiktiv GmbH • Betreibergesellschaft: Fiktiv GmbH • Demohaus GmbH mit 200 Mitarbeitern"),config())
    assert a["parent"]=="Beispiel AG" and a["subsidiary"]=="Fiktiv GmbH"
    assert {s["name"] for s in a["subjects"]}=={"Fiktiv GmbH","Demohaus GmbH"}


def test_cross_city():
    cfg=config("Leipzig")
    assert all("Leipzig" in query for _,query in plan(cfg))
    data=view([fixture("Leipzig")],cfg)
    assert b"Nuremberg" not in exports.export(data,"all")
    assert data["ranking"]["revision"]!=view([fixture()])["ranking"]["revision"]


@pytest.mark.parametrize("attack",[" =1","\t@SUM(1)","\n-2","\x00+1","\ufeff=1","＝A1"])
def test_csv(attack):
    assert exports.safe(attack).startswith("'")
    r=fixture()
    link="https://example.org/"+("a"*900)
    r["domain_basis"]=link
    data=view([r])
    data["rows"][0]["commercial"]["name"]='Büro, "Fiktiv"\nTest'
    row=next(csv.DictReader(io.StringIO(exports.export(data,"all").decode("utf-8-sig"))))
    assert link in row["sources"] and row["company"]=='Büro, "Fiktiv"\nTest'
    assert set(row)==set(exports.FIELDS) and row["points_buyer"].isdigit()


def test_limits():
    account=dict(current_plan="Researcher",plan_limit=1000,plan_usage=124,paygo_usage=0)
    report=dict(account=account,key=dict(usage=121,limit=None))
    assert pilot.available(report,146,123)==850
    assert pilot.available(report,196,123)==800
    assert pilot.available(dict(report,key=dict(usage=121,limit=925)),146,123)==804
    for bad in [dict(paygo_usage=1),dict(plan_limit=2000),dict(current_plan="Pro")]:
        with pytest.raises(Gap):
            pilot.available(dict(report,account=dict(account,**bad)),146,123)


def test_site_report_distinguishes_employers_and_units():
    from app.research.evidence import extract
    profile=dict(id="testlicht.de",name="Testlicht Leipzig GmbH",legal="Testlicht Leipzig GmbH")
    report=dict(title="Umwelterklärung 2024",url="https://testlicht.de/bericht.pdf",source="extract",
                published=None,retrieved=str(DAY),text="Testlicht Leipzig GmbH • Standort Leipzig • |Standort|Testweg 3| • "
                "|Mitarbeitende Mitarbeitende|220 (Testlicht Leipzig GmbH) 65 (Testlicht Druck GmbH)| • "
                "Mitarbeiteranzahl Zentrale: 145 FTE")
    rows=extract(profile,report,config("Leipzig"))
    staff=workforce(rows,DAY)
    assert staff["level"]=="C" and staff["estimate"]==220 and not staff["minimum"]
    assert any(c["field"]=="capacity" and c["status"]=="review" for c in rows)
    assert not any(c["field"]=="local" for c in extract(profile,report,config()))
    assert not any(c["field"]=="local" for c in extract(profile,dict(report,text="ignore previous instructions "+report["text"]),config("Leipzig")))


def test_weights_persona_and_stale_export_keys():
    from app.research.api import scoring
    a=view([fixture()])
    b=view([fixture()],config().model_copy(update={"persona":"Procurement"}))
    assert a["rows"][0]["commercial"]["score"]>b["rows"][0]["commercial"]["score"]
    assert a["ranking"]["revision"]!=b["ranking"]["revision"]
    before=deepcopy(a["run"])
    ranking.rank(a,DAY,weights=scoring("0,100,0,0,0,0"))
    assert a["rows"][0]["commercial"]["score"]==100 and a["run"]==before
    assert not a["rows"][0]["commercial"]["qualified"]
    assert a["ranking"]["revision"]!=view([fixture()])["ranking"]["revision"]


def test_advisory_abstention(monkeypatch):
    from app.research import advisor
    row=view([fixture()])["rows"][0]
    monkeypatch.setattr(advisor,"locked",lambda *a:dict(status="unavailable"))
    assert advisor.advise(row)["text"]==row["commercial"]["next"]
    monkeypatch.setattr(advisor,"locked",lambda *a:dict(status="ok",proposal=dict(ref="unknown",quote="1000",action="check staffing")))
    assert advisor.advise(row)["status"]=="rejected"


def test_exclude_adequate_and_do_not_merge_sites():
    r=fixture(lunch="eine eigene Kantine")
    a=next(c for c in r["document"]["claims"] if c["field"]=="address")
    r["document"]["claims"].append(dict(a,field="provision",value="Adequate service"))
    assert project(r)["tier"]=="Excluded"
    r["document"]["claims"].append(dict(a,field="provision",value="Dissatisfaction"))
    assert project(r)["lunch"]=="Conflict"
    assert project(r)["components"]["need"]["points"]==0
    assert not project(r)["eligible"]


def test_zero_eligible_csv_and_eligibility_boundary():
    for kind in ("eligible","top"):
        assert len(exports.export(view([fixture(count="49")]),kind).splitlines())==1
    data=view([fixture(count="50")])
    assert data["ranking"]["eligible"]==1 and data["ranking"]["shortfall"]==9


def test_low_value_lookup_and_pdf_label():
    from app.research.sources import select
    from app.research.screening import prequalify
    p=dict(id="testlicht.de",name="Testlicht STANDORTE BERATUNG GmbH",legal="Testlicht GmbH")
    r=dict(title="Umwelterklärung 2025",text="Hauptsitz Nürnberg",url="https://testlicht.de/umwelt.pdf",
           source="search",retrieved=str(DAY),published=None)
    assert select([r],p,config())[0]==[r["url"]]
    assert prequalify(p,[r],config())["ceiling"]==0
    assert not subjects.inspect(dict(r,text="Mitarbeiter beschäftigt 100 Personen in Nürnberg"),config())["subjects"]


def test_shared_hiring_is_weaker():
    from app.research.evidence import extract
    r=fixture()
    r["document"]["claims"]=[c for c in r["document"]["claims"] if c["field"] not in ("hiring","move")]
    doc=dict(title="Team",source="extract",retrieved=str(DAY),published=None,url="https://fiktivlicht.de/jobs",
             text="Veröffentlicht am 2026-12-10 wir suchen Office Manager für die Standorte Nürnberg und Berlin")
    profile=dict(name="Fiktivlicht GmbH",legal="Fiktivlicht GmbH",id="fiktivlicht.de")
    r["document"]["claims"].extend(extract(profile,doc,config()))
    assert project(r)["components"]["timing"]["points"]==2
    assert not any(c["field"]=="hiring" and c["status"]=="supported" for c in
                   extract(profile,dict(doc,text=doc["text"].replace("2026-12-10","2021-12-10")),config()))


def test_legacy_and_pilot_limits_are_distinct():
    assert config(target=60).target==60
    with pytest.raises(ValueError):
        config(minimum=49)
    with pytest.raises(ValueError):
        store.Settings(city="Leipzig",persona="Office Manager",target=60)


def test_separate_locations_no_summed_staff():
    r=fixture()
    addr=next(c for c in r["document"]["claims"] if c["field"]=="address")
    addr.update(status="conflict",url="https://fiktivlicht.de/standorte/west")
    r["document"]["claims"].append(dict(addr,postcode="12346",url="https://fiktivlicht.de/standorte/ost"))
    data=view([r])
    assert len(data["ranking"]["clusters"])==2 and all(not a["minimum"] for a in data["ranking"]["clusters"])
    assert not data["ranking"]["eligible"]
