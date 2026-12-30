"""New allocation tests require no network, accounts or credentials."""
from uuid import uuid4
import pytest
from app.research import lead_program as prog,lead_permit
from app.research.provider import Gap


def sample(used=269):
    return dict(account=dict(current_plan="Researcher",plan_limit=1000,plan_usage=used,paygo_usage=0,paygo_limit=None),
                key=dict(usage=used-3,limit=None))


def test_paid_unknown_or_unattributed_usage_stops():
    for k,v in [("paygo_usage",1),("plan_limit",1100),("paygo_enabled",True),("auto_recharge",True),
                ("paygo_limit",200),("current_plan","pro")]:
        s=sample()
        s["account"][k]=v
        with pytest.raises(Gap):prog.balance(s,0,0,75)
    for n in (251,268,270):
        with pytest.raises(Gap):prog.balance(sample(n),0,0,75)
    s=sample()
    s["key"]["usage"]=265
    with pytest.raises(Gap):prog.balance(s,0,0,75)


def test_roll_forward_and_no_releases():
    assert prog.balance(sample(),0,0,75)["safe"]==689
    assert prog.balance(sample(),75,60,125)["safe"]==614
    assert prog.balance(sample(329),75,60,125)["safe"]==614
    assert prog.balance(sample(710),450,441,50)["safe"]==239
    for args in [(460,430,50),(20,21,5),(-1,0,5),(100,70,401)]:
        with pytest.raises(Gap):prog.balance(sample(),*args)
    limited=sample()
    limited["key"]["limit"]=339
    with pytest.raises(Gap):prog.balance(limited,0,0,75)


def test_program_cannot_use_ordinary_grant_or_legacy_scope():
    cfg=prog.config("A",uuid4())
    assert cfg.plan.mode=="discover" and not cfg.plan.source
    assert not lead_permit.allowed(None,cfg,cfg.grant_id,uuid4(),"search")
    for changes in (dict(limit=76),dict(city="Leipzig"),dict(program=None),dict(provider="fixture")):
        with pytest.raises(ValueError):
            lead_permit.Config.model_validate(dict(cfg.model_dump(),**changes))
    assert sum(prog.CAPS.values())==500 and prog.config("E",uuid4()).city=="Leipzig"


def test_public_workplace_attribution_is_stricter_than_legal_identity():
    from app.research import lead_city
    from datetime import date
    cfg=prog.config("A",uuid4())
    def result(title,body,path="anfahrt"):
        page=dict(url="https://musterwerk.de/"+path,text=body,title=title,source="extract",retrieved=str(date.today()))
        return lead_city.local_order(dict(id="musterwerk.de",domain="musterwerk.de",name="Musterwerk GmbH",
              seeds=[page]),cfg)
    address="Musterwerk GmbH • Weidenstraße 6 • 90402 Nürnberg"
    assert result("Anfahrt zum Unternehmen",address)["local"]
    assert result("Unsere neuen Räumlichkeiten",address,"kontakt")["local"]
    for title,b,path in [("Impressum",address,"impressum"),("Kontakt","Pressekontakt "+address,"presse"),
        ("Jobs","Unser Kunde "+address,"karriere"),("Anfahrt zur Niederlassung",address.replace("Nürnberg","Bremen"),"anfahrt")]:
        assert not result(title,b,path)["local"]
