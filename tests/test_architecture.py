"""Synthetic, offline regression cases from the commercial audit."""
import pytest
from app.research import evidence
from app.research.api import summary
from app.research.store import Settings

CFG=Settings(city="Nuremberg",persona="Office Manager")
ORG=dict(id="testlicht.de",legal="Testlicht GmbH",name="Testlicht GmbH",aliases=[])


def row(text,path="team",domain="testlicht.de",source="extract"):
    return dict(url=f"https://{domain}/{path}",title="Testlicht GmbH",text=text,
                retrieved="2026-12-27T18:00:00Z",published=None,source=source)


def facts(text,judge=None):
    doc=evidence.evaluate(ORG,[row(text)],CFG,judge)
    return [c for c in doc["claims"] if c["status"]=="supported"]


def test_industry_and_automatic_completeness():
    doc=evidence.evaluate(ORG,[row("Testlicht GmbH • Wir entwickeln Software für Büros. • Testweg 1, 90402 Nürnberg • "
        "In Nürnberg arbeiten 85 Mitarbeiter. • In Nürnberg haben wir keine Kantine. • HR Director: Ute Testfeld")],CFG,None)
    report=summary(ORG,doc,[],CFG.model_dump())
    assert report["research_complete"] and report["buyer_identified"] and report["commercially_eligible"]
    assert not report["qualified"]
    assert not [c for c in facts("Software Testlicht GmbH • Unsere Kunden entwickeln Software.") if c["field"]=="industry"]


@pytest.mark.parametrize("text",["In Nürnberg wir suchen ab 12.12.2026 einen Office Manager. Jetzt bewerben!",
    "On 2026-03-20 our team opened a Nuremberg office."])
def test_no_semantic_veto(text):
    assert facts(text,lambda x:{"status":"unavailable"})


def test_tiny_employer_and_staff_scope():
    found=facts("Testlicht hat rund zehn Mitarbeitende.")
    assert any(c["field"]=="company_staff" and c["approximate"]==10 for c in found)
    assert not any(c["field"]=="local" for c in found)


def test_publisher_is_not_employer():
    from app.research.events import clues
    article=row("Testlicht GmbH bezieht neue Büroräume in Nürnberg am 4. Mai 2026.","artikel","regionalblatt.de","search")
    event=clues(article,CFG)[0]
    assert event["employer"]=="Testlicht GmbH" and event["publisher"]=="regionalblatt.de"
    assert event["date"]=="2026-05-04" and not event["published"]
    ad=row("Für unseren Kunden in Nürnberg suchen wir Office Manager zum nächstmöglichen Zeitpunkt.",
           "jobs","jobportal.de","search")
    assert not clues(ad,CFG)[0]["employer"]


def test_url_identity():
    from app.research.sources import canonical
    a="https://testlicht.de/jobs?id=23"
    assert canonical(a+"&utm_source=junk#top")==a
    assert canonical(a)!=canonical(a+"1")
    assert not canonical("https://127.0.0.1/test")
    assert not canonical("https://testlicht.de/jobs?redirect=https://internal.test")


@pytest.mark.parametrize("text",["Eine eigene Kantine in Nürnberg ist für die Zukunft vorgesehen.",
    "Eine eigene Kantine ist in Planung.", "Wir hätten gerne eine eigene Kantine.",
    "Wir planen eine eigene Kantine in Nürnberg.", "Our canteen in Nuremberg is proposed for next year."])
def test_plans_never_become_meal_facts(text):
    assert not any(c["field"].endswith("lunch") for c in facts(text))


def test_ai_cannot_fabricate_or_leak():
    def malicious(packet):
        assert "value" not in packet and "field" not in packet
        claim=dict(document=packet["document"],quote=packet["text"],field="local",value="999 Beschäftigte",
                   employer="Testlicht GmbH",scope="local",uncertain=False,date=None)
        return {"status":"ok","claims":[claim]}
    result=facts("In Nürnberg arbeiten 62 Beschäftigte.",malicious)
    assert [c["lower"] for c in result if c["field"]=="local"]==[62]


def test_department_relationship_and_stale_vacancies():
    assert not any(c["field"]=="buyer" for c in facts("Ehemaliger HR Business Partner: Tim Testpunkt"))
    assert not any(c["field"]=="hiring" for c in facts("Nürnberg: Wir suchen einen Office Manager. Abgelaufen am 05.12.2026."))


def test_discovery_quotas():
    from collections import Counter
    from app.research.screening import plan
    assert Counter(n for n,_ in plan(CFG))==dict(workforce=4,signals=3,regional=2,geographic=1)
    with pytest.raises(ValueError):
        Settings(city="Berlin",persona="Office Manager",channel_weights={"regional":99})


def test_priority_and_rejection():
    from app.research.screening import prequalify
    assert prequalify(ORG,[row("Testlicht GmbH • Am Standort Nürnberg arbeiten 155 Beschäftigte.")],CFG)["priority"]=="Priority"
    assert prequalify(ORG,[row("Testlicht GmbH bietet IT für Unternehmen in Nürnberg.")],CFG)["priority"]=="Deferred"


def test_repeated_sources_and_tracking():
    from app.research.sources import select
    rows=[row("Testlicht GmbH • Standort Nürnberg",s,source="search") for s in
          ("jobs?id=1&utm_campaign=ad","jobs?id=1","jobs?id=2")]
    urls,audit=select(rows,ORG,CFG)
    assert len(urls)==2 and len(audit)==3


def test_conflicting_local_evidence():
    doc=evidence.evaluate(ORG,[row("Am Standort Nürnberg arbeiten 51 Menschen."),
                              row("Am Standort Nürnberg arbeiten 82 Menschen.","bericht")],CFG)
    assert all(c["status"]=="conflict" for c in doc["claims"] if c["field"]=="local")



def test_public_job_contact_remains_only_a_hint():
    from app.research.worker import classify
    r=row("Nürnberg • ## Eva Testpunkt Junior Talent Acquisition Specialist Testlicht GmbH", "jobs",source="search")
    doc=classify(ORG,[r],CFG,None,[])
    assert doc["role_hints"][0]["person"]=="Eva Testpunkt"
    assert not summary(ORG,doc,[],CFG.model_dump())["professionals"]


def test_independent_proposal_requires_complete_responsibility_clause():
    text="Bei Testlicht GmbH ist Ute Testfeld für die Personalabteilung zuständig."
    def propose(packet):
        return dict(status="ok",claims=[dict(field="buyer",value="Ute Testfeld",quote=text,
            employer=ORG["legal"],document=packet["document"],scope="company",uncertain=False,hypothesis="contact")])
    assert not [c for c in facts(text) if c["field"]=="buyer"]
    doc=evidence.evaluate(ORG,[row(text)],CFG,propose)
    assert doc["ai_added"]==1 and doc["interpretation"]["unknown"]
    assert not evidence.evaluate(ORG,[row(text.replace("ist","war"))],CFG,propose)["ai_added"]


def test_job_identifiers_survive_repeated_template():
    from app.research.sources import select
    rows=[row("Nürnberg Office Manager vacancy",path,source="search")
          for path in ("jobs?id=42","de/jobs?id=42","jobs?id=43")]
    links,audit=select(rows,ORG,CFG)
    assert len(links)==2 and any("job number" in r["reason"] for r in audit)


def test_posted_is_not_event_date():
    from app.research.events import clues
    event=clues(row("Testlicht GmbH bezieht neue Büroräume in Nürnberg • Veröffentlicht am 11.11.2026"),CFG)[0]
    assert event["published"]=="2026-11-11" and event["date"] is None



def test_event_tokens_and_tenant_resolution():
    from app.research.events import clues
    assert not clues(row("Bewerben Sie sich jetzt. Ihr Partner für projektbezogene Jobs in Nürnberg."),CFG)
    event=clues(row("Projektentwickler: Bauprobe GmbH • Mieter: Testlicht GmbH mietet Bürofläche in Nürnberg."),CFG)[0]
    assert event["employer"]=="Testlicht GmbH" and event["developer"]=="Bauprobe GmbH"



def test_separate_employers_in_directory():
    from app.research.strategy import resolve
    entries=dict(row("Nürnberg • Arbeitgeber: Testlicht GmbH • Arbeitgeber: Mondwerk GmbH",
        "liste","regionalblatt.de","search"),title="Business directory",channel="regional")
    own=[row("Nürnberg Standort","impressum",source="search"),
        dict(row("Nürnberg Standort","impressum","mondwerk.de","search"),title="Mondwerk GmbH")]
    profiles,audit=resolve([entries,*own],CFG,{},None,limit=0)
    assert set(audit[0]["matched_domains"])=={p["id"] for p in profiles}=={"testlicht.de","mondwerk.de"}
    assert all(p["origins"][0]["resolved_subject"]==p["legal"] for p in profiles)


def test_discovery_channel_accounting():
    from app.research.discovery import discover
    class Mock:
        def request(self,job,endpoint,payload):
            job["request_stats"]=dict(reported=1,reserved=1)
            return [row("Nürnberg Standort","standort",source="search")]
    job={}
    cfg=Settings(city="Nuremberg",persona="Office Manager",discovery_requests=4,resolution_requests=0,
                 channel_weights=dict(workforce=25,signals=25,regional=25,geographic=25))
    assert len(discover(job,cfg,Mock()))==1
    stats=job["screening"][0]["channel_requests"]
    assert {s["channel"] for s in stats}==set(cfg.channel_weights)
    assert all(s["hits"]==s["reported"]==s["retained"]==1 for s in stats)



def test_activity_controls_category_even_when_legal_name_suggests_another():
    claims=facts("Wir sind ein mittelständisches Homecare-Unternehmen.")
    assert [c["value"] for c in claims if c["field"]=="industry"]==["Homecare"]
    multi=facts("Wir entwickeln Software. • Wir sind ein Homecare-Unternehmen.")
    assert {c["value"] for c in multi if c["field"]=="industry"}=={"Homecare","Software & IT"}



@pytest.mark.parametrize("text",[
    "In Nürnberg und Würzburg sind zusammen 320 Menschen beschäftigt.",
    "In Würzburg und Nürnberg arbeiten 94 Beschäftigte.",
    "Our offices in Nuremberg and Leeds employ 155 people.",
    "In Nuremberg and Bristol we have 90 employees.",
    "In Nürnberg sowie in Hof arbeiten 121 Mitarbeiter.",
])
def test_shared_city_total_never_establishes_minimum(text):
    assert not [c for c in facts(text) if c["field"]=="local"]


def test_lunch_subsidy_is_not_a_site_or_absence_claim():
    claims=facts("We offer a lunch subsidy to all permanent employees.")
    assert [(c["field"],c["value"]) for c in claims if c["field"].endswith("lunch")]==[("employer_lunch","Meal subsidy")]
