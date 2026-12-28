from copy import deepcopy
import pytest

from tests.test_commercial import fixture, view, config, DAY
from app.research import prospect, exports, ranking


def public(row, cfg=None):
    return view([row],cfg)["rows"][0]["commercial"]["prospect"]


def test_new_score_and_lifecycle_are_not_qualification():
    r=fixture(count="124",lunch="ein Büro")
    p=public(r)
    assert p["components"]["workforce"]["points"]==25
    assert p["components"]["lunch"]["points"]==0 and p["stages"]["potential"]
    assert not any(p["stages"][k] for k in ("complete","export_ready","qualified"))
    assert p["questions"] and all(not c["points"] or c["references"] for c in p["components"].values())
    assert public(r)==p
    assert not public(dict(r,ambiguous=True))["stages"]["potential"]
    r["document"]["claims"]=[]
    p=public(r)
    assert p["score"]==0 and p["confidence"]=="Limited"
    assert not p["stages"]["candidate"]


def test_reachable_maxima_and_evidence():
    a,b=fixture(count="150"),fixture(name="Demohaus")
    for c in a["document"]["claims"]:
        if c["field"]=="buyer":c.update(authority="Documented",current_role=True,scope="local")
        if c["field"]=="lunch" and c["value"]!="Meal subsidy":c["value"]="Dissatisfaction"
    base=view([a,b])
    row=next(x for x in base["rows"] if x["domain"]==a["domain"])
    p=row["commercial"]
    assert p["prospect"]["score"]==100
    assert not p["prospect"]["stages"]["qualified"]
    assert p["score"]==95
    proof=dict(address=p["address"]["value"],ref="ops-demo",url="https://example.org/ops",
               confirmed="2026-12-24",weekday=next(c["weekday"] for c in p["groups"]["presence"] if c.get("weekday")))
    previous=base["ranking"]["revision"]
    ranking.rank(base,DAY,operations={p["domain"]:proof})
    assert row["commercial"]["score"]==100 and previous!=base["ranking"]["revision"]
    assert row["commercial"]["prospect"]["service"]=="Confirmed"
    ranking.rank(base,DAY,operations={p["domain"]:dict(proof,address="different")})
    assert row["commercial"]["score"]==95
    assert public(a)["components"]["geography"]["points"]==0


def test_scope_and_units():
    r=fixture(count="150")
    c=next(x for x in r["document"]["claims"] if x["field"]=="local")
    c.update(report_year=2025)
    p=public(r)
    assert p["components"]["workforce"]["points"]==12 and "Historical" in p["basis"]
    assert not p["stages"]["complete"]
    for field in ("global","capacity","company_staff"):
        c.update(field=field,unit="FTE" if field=="capacity" else "people")
        assert public(r)["components"]["workforce"]["points"]==0
    assert not prospect.area(config(), "Fürth", 6)["included"]
    near=config(scope="municipalities",municipalities=["Fürth"])
    assert prospect.area(near,"Fürth")["included"]
    assert not prospect.area(near,"Schwaig bei Nürnberg")["included"]
    assert prospect.area(config(scope="radius"),"Fürth",25)["included"]
    assert not prospect.area(config(scope="radius"),"Fürth",26)["included"]
    assert not prospect.area(config(scope="radius"),"Fürth")["included"]
    assert not public(fixture("Fürth"))["stages"]["verified_local"]
    assert public(fixture("Fürth"),near)["stages"]["verified_local"]
    from app.research.evidence import extract
    cfg=config(scope="radius")
    def check(km):
        claims=extract(dict(id="testlicht.de",name="Testlicht GmbH"),
          dict(text=f"Teststraße 2, 90762 Fürth, {km} km von Nürnberg",url="https://testlicht.de/",
          title="Testlicht",retrieved="2026-12-27",published=None,source="extract"),cfg)
        return [c for c in claims if c["field"]=="address"]
    assert check(8)[0]["city"]=="Fürth" and check(8)[0]["distance_km"]==8
    assert not check(40)


def test_priority_is_not_weight_dependent_and_dates_are_independent():
    row=fixture(count="85")
    a=public(row)
    weights={k:0 for k in prospect.WEIGHTS}
    weights["geography"]=100
    b=public(row,config(prospect_weights=weights))
    assert a["priority"]==b["priority"] and b["score"]==0 and a["stages"]==b["stages"]
    for c in row["document"]["claims"]:
        if c["field"] in ("move","hiring"):
            c.update(event="2020-01-01",published="2026-12-27")
    assert public(row)["components"]["timing"]["points"]==0


def test_weights_dedup_and_csv():
    r=fixture()
    before=public(r)
    r["document"]["claims"]+=deepcopy(r["document"]["claims"][-1:])
    assert public(r)["score"]==before["score"]
    with pytest.raises(ValueError):config(prospect_weights={"lunch":100})
    weights=dict(prospect.WEIGHTS,workforce=35,lunch=10)
    d=view([fixture()],config(prospect_weights=weights))
    p=d["rows"][0]["commercial"]["prospect"]
    assert p["components"]["workforce"]["cap"]==35
    assert p["components"]["buyer"]["points"]==8
    assert d["ranking"]["stages"]["qualified"]==0
    assert "prospect_score" in exports.export(d,"all").decode("utf-8-sig")
