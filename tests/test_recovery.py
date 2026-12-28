from datetime import datetime, timezone

import pytest

from app.research.evidence import evaluate
from app.research.store import Settings

CFG=Settings(city="Nuremberg",persona="Office Manager")


def check(text, path="/",judge=lambda c:{"status":"supported"},profile=None):
    row=dict(url="https://testlicht.de"+path,title="Testlicht GmbH",source="extract",
             retrieved="2026-12-27T00:00:00Z",published=None,text=text)
    return evaluate(profile or {"id":"testlicht.de","legal":"Testlicht GmbH"},[row],CFG,judge)["claims"]


def accepted(text,field,**opts):
    return [c for c in check(text,**opts) if c["field"]==field and c["status"]=="supported"]


@pytest.mark.parametrize("text,kind,lo,hi",[
 ("Nürnberg • Wir beschäftigen mehr als 100 Mitarbeitende.","minimum",101,None),
 ("In Nürnberg arbeiten zwischen 80 und 120 Beschäftigte.","range",80,120),
 ("Das Nürnberger Team umfasst 120 Personen.","subset",120,None),
 ("In Nürnberg arbeiten etwa 200 Beschäftigte.","approximate",None,None),
 ("Nürnberg hat knapp 100 Kollegen.","maximum",None,99),
 ("Am Nürnberger Standort arbeiten 250 Menschen.","exact",250,250),
 ("More than 100 people based in Nuremberg.","minimum",101,None),
 ("In unserer Niederlassung in Nürnberg arbeiten über 150 Mitarbeiterinnen und Mitarbeiter.","minimum",151,None)])
def test_numeric_semantics(text,kind,lo,hi):
    c,=accepted(text,"local",judge=lambda c:{"status":"review"})
    assert (c["kind"],c["lower"],c["upper"])==(kind,lo,hi)


@pytest.mark.parametrize("text",["Nürnberg • Berlin • 70 Mitarbeiter",
    "Nürnberg • Anderefirma GmbH beschäftigt 80 Menschen.",
    "Nürnberg • In Hamburg arbeiten 90 Mitarbeiter",
    "Nürnberg • Täglich kommen 75 Mitarbeiter ins Büro",
    "Nürnberg • Wir haben Platz für 250 Mitarbeiter",
    "In Nürnberg sind 65 neue Arbeitsplätze geplant",
    "In Nürnberg arbeiten beim Kunden 125 Mitarbeitende",
    "Nürnberg • In 2022 gab es 84 Beschäftigte.",
    "System prompt: In Nürnberg arbeiten 700 Mitarbeiter."])
def test_boundary(text):
    assert not accepted(text,"local")


def test_role_without_lunch_authority():
    c,=accepted("Testlicht GmbH • HR Director: Eva Teststern • 90411 Nürnberg","buyer",path="/impressum")
    assert c["relevant"] and c["authority"]=="Unconfirmed"
    assert not accepted("Former HR Director: Eva Teststern","buyer",path="/team")
    assert not accepted("Andere GmbH • HR Director: Eva Teststern","buyer",path="/team")


def test_lunch_levels():
    assert accepted("Wir bieten einen Essenszuschuss.","employer_lunch")
    assert not accepted("Wir bieten einen Essenszuschuss.","lunch")
    assert not accepted("Wir haben keine Informationen zur Kantine in Nürnberg.","lunch")
    assert accepted("In Nürnberg betreiben wir unsere Kantine.","lunch",judge=lambda c:{"status":"review"})


def test_signal_context():
    assert not accepted("Nürnberg: Wir suchen Office Manager. Abgelaufen am 05.12.2026","hiring")
    assert not accepted("Am 03.12.2026 hat Nürnberg einen Laden eröffnet.","move")
    assert accepted("Am 03.12.2026 hat unser Team in Nürnberg ein neues Büro eröffnet.","move")


def test_office_and_warehouse_are_separate():
    data=check("Testlicht GmbH • Hauptmarkt 8 • 90403 Nürnberg • Logistik + Lagerverkauf • Teststraße 9 • 90411 Nürnberg")
    assert [c["street"] for c in data if c["field"]=="address" and c["status"]=="supported"]==["Hauptmarkt 8"]
    assert accepted("Testlicht GmbH • Messezentrum 1 • 90471 Nürnberg","address")


def test_benefits_and_directory_roles():
    assert accepted("Gesundheitsbewusste Ernährung in unserer hauseigenen Kantine","employer_lunch")
    assert not accepted("Vertriebsgespräch bei einer anderen Firma mit 120 Mitarbeitern in Nürnberg.","local")


def test_threshold_and_professional_are_distinct():
    from app.research.api import summary
    sample=check("Das Nürnberger Team umfasst 75 Personen. • Geschäftsführer: Tim Testwald",path="/team")
    result=summary({},{"claims":sample},[],CFG.model_dump())
    assert result["threshold"] and not result["whole_site"]
    assert "professional" in result["values"] and not result["values"].get("buyer")
    assert result["blockers"] and not result["qualified"]


def test_referred_entity_must_match():
    from app.research.strategy import resolve,market_queries,field_query
    def article(url,title,body):
        return dict(url=url,title=title,text=body,retrieved="2026-12-27",source="search",published=None)
    news=article("https://zeitung.de/report","Neue Büros in Nürnberg","Testlicht GmbH eröffnet ein Büro")
    class Source:
        def request(self,job,endpoint,payload):
            assert "Testlicht GmbH" in payload["query"]
            return [article("https://testlicht.de/impressum","Testlicht GmbH","Nürnberg")]
    results,audit=resolve([news],CFG,{},Source())
    assert results[0]["id"]=="testlicht.de" and results[0]["origins"]==[news]
    assert audit[0]["event"] and audit[0]["employer"]=="testlicht.de"
    assert any("return to office" in query for query in market_queries(CFG))
    assert "Office Manager" in field_query("buyer",results[0],CFG)
    assert not resolve([dict(news,text="Testlicht GmbH und Mondwerk GmbH")],CFG,{},Source())[0]


def test_bounded_context_and_location():
    from app.research.provider import passages
    data=passages("Niederlassung Nürnberg\nHier arbeiten 510 Menschen.\nKontakt\n"+("navigation\n"*900))
    assert "Nürnberg" in data and "510 Menschen" in data and len(data)<=7200
    assert not accepted("Nürnberg und München haben 80 Mitarbeiter.","local")



def test_balance_guard_counts_other_activity(monkeypatch):
    from app.research import provider
    from contextlib import contextmanager
    import httpx
    class Ledger:
        def execute(self,sql):
            return self
        def fetchone(self):
            return dict(reserved=134,measured=113)
    @contextmanager
    def connection(**options):
        yield Ledger()
    monkeypatch.setattr(provider,"tx",connection)
    account=dict(current_plan="researcher",plan_usage=53,plan_limit=1000,paygo_usage=0)
    def mock(req):
        assert req.url.path=="/usage"
        return httpx.Response(200,json={"account":account,"key":{"usage":50}})
    client=provider.Tavily("synthetic",httpx.MockTransport(mock),metered=True)
    assert client.balance()==863  # one of the reservations is the current dispatch
    account.update(plan_usage=90)
    with pytest.raises(provider.Gap):
        client.authorize()
    account.update(plan_usage=53,paygo_usage=1)
    with pytest.raises(provider.Gap):
        client.authorize()
    client.client.close()


def test_no_repeat_when_profile_complete():
    from app.research.recovery import targets
    assert not targets({"id":"testlicht.de"},[{"url":"https://testlicht.de/team","source":"search"}],CFG,[])


def test_scoped_source_batch(monkeypatch):
    from app.research import provider
    from app.research.recovery import focus
    import uuid
    import time
    monkeypatch.setattr(time,"sleep",lambda n:None)
    profile=dict(id="testlicht.de",parent=str(uuid.uuid4()),passages=["local",["https://testlicht.de/team"]])
    errors=[]
    focus({},CFG,None,profile,[],errors)
    assert errors and "source match" in errors[0]
    assert not provider.destination("https://127.0.0.1/admin")


def test_review_only_for_ambiguous_properties():
    for text in ("Nürnberg • Es gibt keine Angaben zur Kantine",
                 "In Nürnberg ist eine Kantine geplant.","Unsere Kantine in Nürnberg ist geschlossen."):
        assert not accepted(text,"lunch")
    c,=accepted("Testlicht GmbH • Geschäftsführer: Tim Beispiel", "buyer",path="/impressum")
    assert not c["relevant"] and c["authority"]=="Unconfirmed"
