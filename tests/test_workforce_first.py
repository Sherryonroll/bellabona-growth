import pytest
from app.research import workforce_first as wf, prospect, register
from app.research.provider import Gap
from tests.test_commercial import config, fixture, view, DAY


def gate(n=0,limit=2):
    return dict(requests=[{"query":str(i)} for i in range(n)],assessment=[{"name":"Old"}]*150,
                closed=False,ceiling=limit)


def test_checkpoint_caps_and_exhaustion():
    for limit in [2,5,6,15,30]:
        wf.check(gate(limit-1,limit),limit-1)
        with pytest.raises(Gap):wf.check(gate(limit,limit),limit)
        with pytest.raises(Gap):wf.check(dict(gate(),closed=True),0)
    assert wf.advance(gate(1),[],[])==5
    assert wf.advance(gate(2),[],[])==6
    for limit in [5,6,15,30]:
        with pytest.raises(Gap):wf.advance(gate(limit,limit),[],[])
    with pytest.raises(Gap):wf.order(gate(),"ranking",config(),[])
    with pytest.raises(Gap):wf.order(gate(1),"plant",config(),[])
    assert wf.FLOOR==735


def test_new_site_evidence_required():
    rows=[dict(text=f"{name} GmbH am Standort Nürnberg 110 Mitarbeiter 90411 Nürnberg",title=name,
               url="https://example.org/"+name,source="search") for name in ("Testlicht","Testfirma")]
    checks=[dict(index=i,quote=r["text"],employer=r["title"],quantity="110",reviewed_site=True,
                 new_observation=True,verification_path=r["url"]) for i,r in enumerate(rows)]
    assert wf.advance(gate(2),rows,checks)==15
    assert wf.advance(gate(2),rows,checks[:1])==6
    assert wf.advance(gate(15,15),rows,checks)==30
    with pytest.raises(Gap):wf.advance(gate(15,15),rows,checks[:1])
    with pytest.raises(Gap):wf.advance(gate(2),rows,[checks[0]]*2)
    with pytest.raises(Gap):wf.advance(gate(2),rows,[dict(checks[0],quantity="190")])
    assert len(wf.order(gate(1),[0,1],config(),rows)["urls"])==2
    assert list(wf.observations(rows[0],config()))[0]["preferred"]
    assert not list(wf.observations(dict(rows[0],text="Nürnberg weltweit 110 Mitarbeiter"),config()))[0]["preferred"]
    assert "Leipzig" in wf.plan(config("Leipzig"))["directory"]


def test_resolution_needs_local_scale_and_reviewed_stage():
    row=dict(url="https://www.keytobavaria.de/firmendetails/demo",text="# Demohaus GmbH ## 125 Beschäftigte (Standort) 90411 Nürnberg")
    assert "Demohaus" in wf.order(gate(2,15),{"verify":0},config(),[row])["query"]
    for change in (row["text"].replace("125","15"),row["text"].replace("Nürnberg","Bonn")):
        with pytest.raises(Gap):wf.order(gate(2,15),{"verify":0},config(),[dict(row,text=change)])
    with pytest.raises(Gap):wf.order(gate(1),{"verify":0},config(),[row])


def test_cost_floor_and_unauthorized_provider(monkeypatch):
    from app.research import pilot
    from types import SimpleNamespace
    monkeypatch.setattr(pilot,"probe",lambda p:735)
    job={"run":"test","config":{"commercial":True}}
    provider=SimpleNamespace(metered=True,pilot_run="test")
    with pytest.raises(Gap):wf.permit(provider,job)
    monkeypatch.setattr(pilot,"probe",lambda p:736)
    wf.permit(provider,job)
    provider.pilot_run="wrong"
    with pytest.raises(Gap):wf.permit(provider,job)


def test_directory_replay_keeps_locality_and_scope():
    from app.research.directory_sites import candidates
    source=dict(url="https://www.keytobavaria.de/firmendetails/demo",retrieved="2026-12-28",
                text="# Demohaus GmbH ## IT - 87 Beschäftigte (Standort)")
    addr=dict(source,text="Demohaus GmbH • Straße • Demo 9 • PLZ • / Ort • 90411 Nürnberg Landkreis")
    assert not list(candidates([source],config()))
    assert not list(candidates([source,dict(addr,url=addr["url"]+"2")],config()))
    assert not list(candidates([source,dict(addr,text=addr["text"].replace("Nürnberg","Berlin"))],config()))
    assert not list(candidates([source,addr,dict(source,text=source["text"].replace("87","300"))],config()))
    hit,=list(candidates([source,addr,source],config()))
    assert hit["quantity"]==87 and not hit["confirmed_current"] and not hit["qualified"]


def test_register_ignores_unsourced_fields_and_formula():
    r=dict(id="x",employer="=SUM(1)",domain="Unknown",original="B",snapshot_domain="",
           current_score="Unscored",review_band="Hold",review_basis="Review",cohort="New membership hold",
           workplace="Unknown",industry="Software",scale="1000",local_estimate="Unknown",
           lunch="Unknown",current_tier="Unassessed",next="Check")
    data=register.project([r],[],{},config(),DAY)
    assert data[0]["prospect"]["score"]==0 and not data[0]["prospect"]["priority"]
    assert b"'=SUM" in register.export(data)
    with pytest.raises(ValueError):register.project([r,r],[],{},config(),DAY)


@pytest.mark.parametrize("size,points",[(49,0),(50,20),(99,20),(100,25),(500,25),(501,20)])
def test_bands(size,points):
    p=view([fixture(count=str(size))])["rows"][0]["commercial"]["prospect"]
    assert p["components"]["workforce"]["points"]==points


def test_buyer_and_incumbent_holds():
    row=fixture(lunch="eine eigene Kantine")
    c=next(c for c in row["document"]["claims"] if c["field"]=="buyer")
    c.update(scope="company",direct=True)
    p=view([row])["rows"][0]["commercial"]["prospect"]
    assert p["components"]["buyer"]["points"]==5 and p["hold"] and not p["stages"]["potential"]
    assert not p["stages"]["qualified"]
    assert not prospect.area(config(),"Schwaig bei Nürnberg")["included"]
