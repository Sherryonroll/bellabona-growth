import csv
import io
import pytest

from app.research import inventory, market, planning, provider, store
from tests.test_commercial import config


def test_discovery_limits():
    cfg=config("Leipzig")
    assert all("Leipzig" in q for _,q in market.plan(cfg))
    assert "Nürnberg" in market.plan(config())[0][1]
    actions=market.requests(cfg,[1,2],[],{})
    for invalid in [[1],[0],[100],["url"],[["1.2"]],list(range(1,12))]:
        with pytest.raises(provider.Gap):
            market.requests(cfg,invalid,actions,{})
    links={"3.2":"https://testlicht.de/kontakt"}
    assert market.requests(cfg,[["3.2"]],actions,links)[0]["urls"]==list(links.values())
    with pytest.raises(provider.Gap):
        market.requests(cfg,[["3.2"]],actions+[dict(urls=list(links.values()))],links)


def test_directory_and_separate_tenants():
    row=dict(url="https://beispielverzeichnis.de/unternehmen",title="Firmen in Leipzig",
             text="Testlicht GmbH am Standort Leipzig mit 160 Mitarbeitern Software • "
                  "Teststern AG am Standort Leipzig mit 60 Beschäftigten • "
                  "Vermieter: Musterwerk GmbH • Testlicht GmbH am Standort Leipzig",retrieved="2026-12-28")
    raw=inventory.scan([row],config("Leipzig"),{"testlicht"})
    final=inventory.consolidate(raw)
    assert len(final)==3 and len(raw)==4
    assert all(not x["domain"] and x["excerpt"] in row["text"] for x in final)
    assert final[-1]["category"]=="D"
    assert final[0]["category"]=="A" and final[0]["previous"]
    exported=inventory.export([dict(final[0],employer="=UNTRUSTED")])
    assert next(csv.DictReader(io.StringIO(exported.decode("utf-8-sig"))))["employer"].startswith("'=")


def test_units():
    for line,kind in [("Berlin 200 FTE","FTE"),("150 Arbeitsplätze","capacity"),
            ("weltweit 900 Mitarbeiter","company/group"),("am Standort Nürnberg 50 bis 100 Mitarbeiter","local range"),
            ("an vier Standorten 130 Mitarbeiter","multi-site"),("2018 am Standort Nürnberg 80 Mitarbeiter","dated local clue")]:
        assert inventory.indicator(line,config())[0]==kind


def test_directory_columns_and_membership_boundaries():
    row=dict(url="https://liste.de/firmen",title="Mitglieder",retrieved="2026-12-28",
             text="Firmenmitglieder • Testwerk AG • Berlin • Teststern GmbH • Leipzig • "
                  "| 2. Musterbau 04103 Leipzig · über 250 Mitarbeiter | "
                  "Company | Location | Employees | #2 | Testlicht | Leipzig, DE | 123 |")
    result={r["employer"]:r for r in inventory.consolidate(inventory.scan([row],config("Leipzig")))}
    assert result["Teststern GmbH"]["city"]=="Leipzig"
    assert result["Teststern GmbH"]["category"]=="C"
    assert "Membership alone" in result["Teststern GmbH"]["reason"]
    assert result["Testwerk AG"]["category"]=="C"
    assert result["Musterbau"]["workforce"]=="directory band"
    assert result["Testlicht"]["indicator"]=="123"
    assert all(r["category"]!="A" and not r["domain"] for r in result.values())


def test_review_is_bound_to_retained_source_and_never_qualifies():
    quote="Musterlicht GmbH Leipzig Software 200 Mitarbeiter weltweit"
    docs={"1.1":dict(text=quote,ref="1.1",url="https://liste.de/firmen",
                    title="Firmen",retrieved="2026-12-28")}
    choice=dict(document="1.1",employer="Musterlicht GmbH",excerpt=quote,category="B",
                role="member",industry="IT",indicator="200",workforce="company/group",
                reason="Check staffing",source_type="Directory")
    result=inventory.review(docs,config("Leipzig"),set(),[choice])[0]
    assert not result["domain"] and "qualified" not in result
    for changed in [dict(excerpt="Another site"),dict(category="A"),dict(indicator="201"),
                    dict(own_site=True),dict(support=[("1.1","unrelated")]),dict(role="intermediary")]:
        with pytest.raises(ValueError):
            inventory.review(docs,config("Leipzig"),set(),[dict(choice,**changed)])
    with pytest.raises(ValueError):
        inventory.review(docs,config("Berlin"),set(),[choice])
    with pytest.raises(ValueError):
        inventory.review(docs,config("Leipzig"),set(),[choice,choice])


def test_ranking_number_and_adjacent_town():
    row=dict(url="https://liste.de/firmen",title="Firmen in Leipzig",retrieved="2026-12-28",
             text="| 1.500 Mitarbeiter | 4. 000 Mitarbeiter | Testwerk AG 04103 Leipzig Musterbau GmbH 10115 Berlin |")
    result=inventory.scan([row],config("Leipzig"))
    assert [r["employer"] for r in result]==["Testwerk AG","Musterbau GmbH"]
    assert result[1]["category"]=="C"


def test_spend_hold():
    from tests.test_commercial import fixture,project
    p=project(fixture(lunch="eine eigene Kantine"))
    assert p["research"]["priority"] and p["research"]["maximum"]==0


def test_ledger_floor_and_prior():
    class Fake:
        def execute(self,*a):return self
        def fetchone(self):
            return dict(reserved=146,ceiling=146,first=14,one=True,previous_count=36,two=True,
                        tickets=226,prior=168,measured=198,problems=0)
    market.ledger(Fake(),None,30)
    for n in (29,31):
        with pytest.raises(provider.Gap):
            market.ledger(Fake(),None,n)
    report=dict(account=dict(current_plan="free",paygo_usage=0,plan_limit=1000,plan_usage=199),key=dict(usage=196,limit=None))
    assert market.available(report,226,198)==770
