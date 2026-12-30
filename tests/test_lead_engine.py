"""Synthetic employers only. These tests never use the network."""
from datetime import date

import pytest

from app.research import lead_facts, lead_rank
from app.research.store import Settings

TODAY = date(2026, 12, 30)
CFG = Settings(city="Leipzig",persona="Office Manager",commercial=True)
NAME = "Wolkenprobe GmbH"
BASE = NAME+" · Büro Leipzig · Teststraße 3, 04109 Leipzig · Branche: Softwareentwicklung. "


def page(text,host="wolkenprobe.de",path="standort"):
    return dict(url=f"https://{host}/{path}",source="extract",retrieved="2026-12-29",published=None,
                title=NAME+" Büro Leipzig",text=text)


def examine(text, *other):
    profile=dict(id="wolkenprobe.de",name=NAME,domain="wolkenprobe.de",seeds=[page(BASE+text),*other])
    doc=lead_facts.analyze(profile,CFG,TODAY)
    return lead_rank.project(profile,doc,CFG,TODAY)


@pytest.mark.parametrize("quantity,expected",[("2.000",2000),("2,000",2000),("2000",2000),("50",50)])
def test_site_amount(quantity,expected):
    r=examine(f"Am Standort Leipzig arbeiten {quantity} Mitarbeitende.")
    assert r['fields']['workforce']['lower']==expected


@pytest.mark.parametrize("wording",["Weltweit 2.000 Mitarbeitende.","Am Standort Leipzig 550 FTE.",
   "Am Standort Leipzig 200 Arbeitsplätze.","Region Leipzig 800 Beschäftigte.","Im Jahr 2026 eröffnet.","Am Standort Leipzig sind 2 904 1 Mitarbeiter beschäftigt.",
   "The Berlin plant employs more than 300 people who serve Leipzig."])
def test_scope(wording):
    assert examine(wording)['fields']['workforce']['status']=="Unknown"


def test_meal_and_buyer():
    r=examine("Am Standort Leipzig bieten wir Essenszuschuss. Office Manager: Mila Musterfrau.")
    assert r['fields']['canteen']['status']=="Unknown" and r["points"]["lunch"]==0
    assert r["buyer"] and not r['authority'] and not r["complete"]
    assert not examine("Job für Kunden. Office Manager: Mila Musterfrau.")['buyer']


def test_separate_fields():
    r=examine("Am Standort Leipzig arbeiten 120 Mitarbeitende. Am Standort Leipzig haben wir keine Kantine. "
              "Office Manager: Mila Musterfrau.")
    assert r["complete"] and r["local"] and not r["qualified"] and not r["approved"]
    assert r['fields']['canteen']['value']=="Confirmed absence"
    assert not examine("Unsere Kantine in Berlin.")["complete"]


def test_conflict():
    r=examine("Am Standort Leipzig arbeiten 130 Beschäftigte.",
              page("Am Standort Leipzig arbeiten 330 Beschäftigte.",path="work"))
    assert r['fields']['workforce']['status']=="Conflicting" and r['points']['workforce']==0


def test_closed_role_on_another_line_and_mismatched_metadata():
    event="Wolkenprobe GmbH sucht ab sofort einen HR Manager in Leipzig seit 12.12.2026."
    assert not examine(event+" Jetzt bewerben! Diese Stelle ist bereits besetzt.")["current"]
    assert not examine("",dict(page(event,path="jobs"),hiring_organization="Andere GmbH"))["current"]
    assert not examine(event+" Vacancy closed.")["current"]


def test_negated_subsidy_and_offsite_canteen():
    r=examine("Am Standort Leipzig bieten wir keinen Essenszuschuss. "
              "Am Standort Leipzig liegt eine Kantine unserer Nachbarn.")
    assert r["fields"]["meals"]["status"]=="Unknown" and r["fields"]["canteen"]["status"]=="Unknown"


def test_events():
    event="Wolkenprobe GmbH eröffnete am 10.12.2026 ein neues Büro in Leipzig."
    old=examine("Am 1. September 2025 hat Wolkenprobe GmbH ein neues Büro in Leipzig eröffnet.")
    assert any(e['status']=='Historical event' for e in old['signals'])
    r=examine(event,page(event,path="copy"),page(
      "Wolkenprobe GmbH sucht ab sofort einen HR Manager in Leipzig. Jetzt bewerben! Veröffentlicht am 18.12.2026",path="job"))
    assert len(r['current'])==2 and r['points']['timing']==10
    for s in ("Andere GmbH eröffnet am 12.12.2026 ein Büro in Leipzig.",
              "Wolkenprobe GmbH eröffnet am 12.12.2027 ein Büro in Leipzig.",
              "Wolkenprobe GmbH eröffnete am 12.12.2024 ein Büro in Leipzig.",
              "Wolkenprobe GmbH plant ein neues Büro in Leipzig.",
              "Karriere. Jobs. HR Manager in Leipzig.", "Wolkenprobe GmbH sucht HR Manager in Berlin."):
        assert not examine(s)['current']
