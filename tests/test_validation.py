import pytest
from app.research import planning, validation, store, pilot
from app.research.provider import Gap, Tavily


@pytest.mark.parametrize("slot",[1,2,3,4])
def test_grouped_plan(slot):
    cfg=store.Settings(commercial=True,city="Nuremberg",persona="Office Manager")
    p=dict(name="Beispiel GmbH",domain="beispiel.de",staff=dict(level="C"),capacity=None,
           lunch="Unknown",branches=[])
    groups=list(planning.validation_queries(p,cfg,validation.KINDS[slot-1]))
    queries=[q for group in groups for _,q in group]
    assert len(set(queries))+len(groups)==validation.CAPS[slot-1]
    assert all('"Beispiel GmbH" "Nürnberg"' in q for q in queries)
    assert {field for group in groups for field,_ in group}=={"local","lunch","benefits","buyer","hiring","move"}


def test_key_and_floor():
    report=dict(account=dict(current_plan="free",paygo_usage=0,plan_usage=124,plan_limit=1000),
                key=dict(usage=121,limit=None))
    assert pilot.available(report,196,171)==800
    report["key"]["limit"]=935
    assert pilot.available(report,160,135)<836
    del report["key"]["limit"]
    with pytest.raises(Gap):
        pilot.available(report,160,135)


def test_wrong_lane():
    with pytest.raises(Gap):
        validation.permit(Tavily("fake",metered=True),{"run":"wrong"})


def test_mismatch_and_no_discovery():
    cfg=store.Settings(commercial=True,city="Nuremberg",persona="Office Manager")
    profile=dict(name="Testlicht AG",id="testlicht.de",domain_basis="https://testlicht.de/kontakt",seeds=[])
    page=dict(title="Testlicht AG",url=profile["domain_basis"],text="Testlicht AG Teststraße 4, 90411 Nürnberg",
              source="extract",retrieved="2026-12-27",published=None)
    job=dict(config=cfg.model_dump(),unit=profile["id"],run="test",validation=1)
    calls=[]
    class Empty:
        def request(self,job,endpoint,payload):
            calls.append(endpoint)
            return []
    with pytest.raises(Gap,match="Repeated employer mismatch"):
        validation.cycle(Empty(),job,profile,[page])
    assert calls==["search","search"]
