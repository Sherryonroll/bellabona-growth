from datetime import date

from app.research import lead_facts,lead_rank
from app.research.store import Settings

DAY=date(2026,12,30)
CONFIG=Settings(city="Bremen",persona="Office Manager",commercial=True)


def record(text,kind="extract"):
    return dict(url="https://www.wolkentest.de/impressum",source=kind,retrieved="2026-12-27",published=None,
                title="Impressum Wolkentest",text=text)


def test_same_document_public_role():
    direct=record("Testweg 18 • 12345 Bremen • Geschäftsführer: Mila de Probe • Registernummer 123")
    other=record("Andere GmbH Testweg 18 12345 Bremen Geschäftsführerin: Mona Beispiel","search")
    profile=dict(id="wolkentest.de",name="Wolkentest GmbH",seeds=[direct,other])
    assert not lead_facts.analyze(profile,CONFIG,DAY)["fields"]["buyer"]["ref"]
    profile["seeds"].append(record("Wolkentest GmbH Testweg 18 12345 Bremen","search"))
    buyer=lead_facts.analyze(profile,CONFIG,DAY)["fields"]["buyer"]
    assert buyer["person"]=="Mila de Probe" and not buyer["authority"]
    assert "Imprint" in buyer["method"]
    profile["seeds"][-1]["url"]="https://www.wolkentest.de/other"
    assert not lead_facts.analyze(profile,CONFIG,DAY)["fields"]["buyer"]["ref"]


def test_wrong_site_and_footnote():
    p=dict(id="wolkentest.de",name="Wolkentest GmbH",seeds=[record("Wolkentest GmbH • Am Standort München arbeiten 300 Mitarbeitende in Kooperation mit Bremen.")])
    assert lead_facts.analyze(p,CONFIG,DAY)["fields"]["workforce"]["status"]=="Unknown"


def test_repeated_claim_links_and_order():
    p=dict(id="wolkentest.de",name="Wolkentest GmbH",seeds=[
        record("Wolkentest GmbH • Büro Bremen • Testweg 18, 12345 Bremen • "
               "Am Standort Bremen arbeiten 110–190 Beschäftigte. Am Standort Bremen betreiben wir eine Kantine.")])
    p["seeds"]*=3
    d=lead_facts.analyze(p,CONFIG,DAY)
    r=lead_rank.project(p,d,CONFIG,DAY)
    assert r["points"]["workforce"]==25 and r["points"]["lunch"]==0 and d["captures"]==1
    assert lead_rank.project(p,d,CONFIG.model_copy(update={"maximum":150}),DAY)["points"]["workforce"]==0
    assert all(r["trace"][key] for key,v in r["points"].items() if v)
    assert not lead_rank.project(p,d,CONFIG,date(2028,1,1))["local"]
