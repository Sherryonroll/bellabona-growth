from datetime import date
from uuid import uuid4

import pytest

from app.research import lead_facts as facts, lead_permit, lead_rank, lead_worker

DAY=date(2026,12,30)


def config(**extra):
    return lead_permit.Config(**dict(dict(grant_id=str(uuid4()),city="Leipzig",persona="Office Manager",
        commercial=True,provider="fixture",target=5),**extra))


def page(text,path="team",source="extract",**extra):
    return dict(url="https://beispielwerk.de/"+path,title="Beispielwerk GmbH Büro Leipzig",
                text=text,source=source,retrieved="2026-12-29",**extra)


def profile(*pages):
    return dict(id="beispielwerk.de",domain="beispielwerk.de",name="Beispielwerk GmbH",seeds=list(pages),origin="test")


def analyze(text):
    return facts.analyze(profile(page(text)),config(),DAY)


def test_separate_auxiliary_meals():
    r=analyze("Wie sieht mein erster Arbeitstag aus? • Rundgang und gemeinsames Mittagessen im Team.")
    assert r["fields"]["meals"]["value"]=="Onboarding lunch"
    assert r["fields"]["canteen"]["status"]=="Unknown"
    assert analyze("Am Standort Leipzig feiern wir mit dem Grill auf der Terrasse.")["fields"]["meals"]["value"]=="Leisure facilities"


def test_reject_word_collisions():
    for text in ("Daten aus anderen Quellen bezogen werden.","Im Jahr 1908 eröffnete er seine erste Druckerei.",
                 "Stellenangebote und Karriere im Team Leipzig."):
        assert not analyze(text)["signals"]


def test_partial_date():
    events=analyze("Beispielwerk GmbH bezieht im Winter 2023 den neuen Firmensitz in Leipzig.")["signals"]
    assert events and events[0]["status"]=="Historical event" and events[0]["period"]=="2023"
    assert not events[0]["event_date"]


def test_shared_entity_counts():
    text="Standort Leipzig • |Mitarbeitende A Mitarbeitende B|190 (Beispielwerk GmbH) 50 (Zweites Beispiel AG)|"
    r=analyze(text)
    assert r["fields"]["workforce"]["status"] not in facts.VALID
    assert {v["count"] for v in r["staff_rows"]}=={190,50}
    assert [v["count"] for v in r["staff_rows"] if v["entity_match"]]==[190]
    assert all(not v["period"] for v in r["staff_rows"])


@pytest.mark.parametrize("text,lo,hi",[
    ("Am Standort Leipzig beschäftigen wir etwa 1.250 Angestellte.",1250,1250),
    ("Our Leipzig site employs about 1,200 to 1,450 workers.",1200,1450)])
def test_language_counts(text,lo,hi):
    f=analyze(text)["fields"]["workforce"]
    assert (f.get("lower"),f.get("upper"))==(lo,hi)


def test_city_name_does_not_negate_workforce():
    p=profile(page("Am Standort Hannover arbeiten 170 Mitarbeitende."))
    assert facts.analyze(p,config(city="Hannover"),DAY)["fields"]["workforce"].get("lower")==170


def test_year_is_not_headcount():
    assert analyze("Am Standort Leipzig arbeiten seit 2025 Mitarbeiter.")["fields"]["workforce"]["status"]=="Unknown"

def test_discovery_uses_one_strong_page_before_additional_queries():
    p=profile(page("Beispielwerk GmbH · Büro Leipzig · Teststraße 4, 04109 Leipzig · Branche: Maschinenbau. "
                   "Am Standort Leipzig arbeiten 145 Beschäftigte.",path="standort"))
    recorded=lead_worker.Recorded(p["seeds"])
    p.update(ceiling=2,seeds=[dict(p["seeds"][0],source="search")])
    cfg=config(plan={"mode":"discover","allowance":20})
    result=lead_worker.enrich(p,cfg,{},recorded)
    assert recorded.calls[0]=="extract"
    assert result["fields"]["workforce"].get("lower")==145
    assert result["research"]["reserved"]<=2


def test_three_gaps_and_timing_in_five_units():
    p=profile()
    p.update(ceiling=5,hold=True,legacy_rank=1,prior={
        k:facts.fact(v,"Verified",page("Workplace"),v) for k,v in
        [("address","Teststraße 4, 04109 Leipzig"),("website","https://beispielwerk.de/"),("industry","Manufacturing")]})
    recorded=lead_worker.Recorded([page("Karriere Benefits Mittagessen. Am Standort Leipzig arbeiten 150 Beschäftigte.")])
    report=lead_worker.enrich(p,config(plan={"mode":"discover","allowance":5}),{},recorded)
    assert set(report["research"]["investigated"])=={"buyer","workforce","canteen","timing"}
    assert recorded.calls.count("extract")==1 and len(recorded.calls)==5


@pytest.mark.parametrize("line,label",[
    ("Wir bieten werktäglich ein Mittagessen.","Recurring lunch"),
    ("Our team lunch is paid at your own expense.","Employee-funded meal"),
    ("Lunch with an external lunch provider.","External lunch provision"),
    ("Der Arbeitgeber zahlt einen Essenszuschuss.","Meal subsidy"),
    ("Event catering at our workshop.","Event catering"),
    ("Gemeinsames Mittagessen im Team.","Occasional team meal"),
    ("Es gibt eine Teeküche am Standort Leipzig.","Kitchen facilities")])
def test_meal_types_do_not_count_as_canteens(line,label):
    r=analyze(line)
    assert r["fields"]["meals"]["value"]==label
    assert r["fields"]["canteen"]["status"]=="Unknown"


def test_relevant_passage_same_report_is_not_discarded():
    from app.research import lead_pages as pages
    old=page("Annual report • […] • Environmental indicators","environment.pdf",partial=True)
    snippet=page("Am Standort Leipzig sind 120 Beschäftigte im Büro des Unternehmens tätig.","environment.pdf","search")
    choice=pages.rank([old,snippet],["workforce"],"Leipzig")[0]
    assert choice["score"]>0 and choice["cache"]=="Partial prior capture"
    assert pages.freshness([old],dict(old))=="Same content"
    assert pages.freshness([old],dict(snippet,period="2026"))=="Different reporting period"
    assert pages.freshness([old],dict(snippet,edition="2026"))=="Different edition"
    assert pages.freshness([old],dict(snippet,published="2026-03-10"))=="Newer publication"


def test_diagnostics_use_only_observable_reasons():
    from app.research.lead_pages import diagnostics
    urls=["https://beispielwerk.de/"+str(n) for n in range(10)]
    rows=[dict(url=urls[0],raw_content=""),dict(url=urls[1],raw_content="first"),
          dict(url=urls[2],raw_content="first"),dict(url=urls[3],unsupported=True),
          dict(url=urls[4],raw_content={}),dict(url=urls[5],raw_content="ok",original_url=urls[6])]
    statuses=[d["reason"] for d in diagnostics(urls,dict(results=rows,failed_results=[dict(url=urls[7])]))]
    assert statuses==["Empty content","Captured","Duplicate content","Unsupported document","Parsing failure",
                      "Missing provider result","Redirect","Provider extraction failure",
                      "Missing provider result","Missing provider result"]


def test_relevance_is_field_specific():
    from app.research.lead_pages import assess
    for slug in ("pricing","agb","privacy","datenschutz","mediadaten","anlieferbedingungen"):
        assert not assess(page("Management Benefits Mitarbeiter",slug),["buyer","canteen","workforce"])[0]
    assert assess(page("Legal company information","impressum"),["website"])[0]>0
    assert assess(page("Staff restaurant and kitchen","karriere"),["canteen"])[0]>0


def test_discovery_coverage_and_no_live_auth():
    from app.research.lead_planning import territories,distribute
    cfg=config(plan={"mode":"discover","allowance":500,"buyers":["Workplace Manager"]})
    phrases=list(territories(cfg,30,{}))
    assert len({k for k,q in phrases})==15
    assert any("employee" in q for k,q in phrases) and any("Mitarbeit" in q for k,q in phrases)
    companies=[{} for _ in range(140)]
    distribute(companies,440,"selective")
    assert sum(p["ceiling"] for p in companies)==440
    assert min(p["ceiling"] for p in companies)>=2
    with pytest.raises(ValueError):
        config(provider="tavily",limit=500,plan={"mode":"discover","allowance":500})
    with pytest.raises(ValueError):
        config(plan={"mode":"enrich","allowance":5})


def test_identity_and_period_for_structured_rows():
    r=analyze("Standort Leipzig • Berichtsjahr 2026 • |Mitarbeitende|190 (Beispielwerk GmbH) 50 (Zweites Beispiel AG)|")
    assert r["fields"]["workforce"].get("lower")==190
    assert sum(s["support"] for s in r["staff_rows"])==1
    old=analyze("Standort Leipzig • Berichtsjahr 2023 • |Mitarbeitende|190 (Beispielwerk GmbH)|")
    assert old["fields"]["workforce"]["status"] not in facts.VALID

def test_two_sources_prove_operating_address_without_using_imprint_alone():
    address="Beispielwerk GmbH • Wiesenstr. 14 • 04109 Leipzig"
    legal=page(address,"impressum")
    work=page(address,"karriere")
    for p in (legal,work):
        p["title"]="Beispielwerk GmbH"
    assert facts.analyze(profile(legal),config(),DAY)["fields"]["address"]["status"]=="Unknown"
    evidence=facts.analyze(profile(legal,work),config(),DAY)["fields"]["address"]
    assert evidence["status"]=="Verified" and evidence.get("second_source")==work["url"]
    for bad in [dict(work,text=address.replace("Beispielwerk","Andere")),dict(work,text="Rechnungsadresse "+address),
                dict(work,text=address.replace("14","15")),dict(work,source="search")]:
        assert facts.analyze(profile(legal,bad),config(),DAY)["fields"]["address"]["status"]=="Unknown"


def test_followup_checks_attendance_and_preferred_buyer_without_inflating_coverage():
    from app.research.lead_planning import opportunities
    cfg=config(plan={"mode":"discover","allowance":20})
    origin=profile(page("Beispielwerk GmbH · Büro Leipzig · Teststraße 4, 04109 Leipzig · Branche: Maschinenbau. "
                        "Am Standort Leipzig arbeiten 145 Beschäftigte. Am Standort Leipzig haben wir keine Kantine. "
                        "HR Manager: Ella Beispiel."))
    row=lead_rank.project(origin,facts.analyze(origin,cfg,DAY),cfg,DAY)
    assert row["complete"] and not row["matched"] and not row["icp"]
    assert opportunities(row)==["timing","buyer","attendance"]
    origin["seeds"].append(page("Office Manager: Lena Muster. Am Standort Leipzig arbeiten wir regelmäßig vor Ort.","offices"))
    revised=lead_rank.project(origin,facts.analyze(origin,cfg,DAY),cfg,DAY)
    assert revised["matched"] and revised["icp"] and revised["complete"] and opportunities(revised)==["timing"]


def test_selective_replay_respects_editions_and_never_uses_live_basic_fallback():
    from app.research import lead_simulation,provider
    cfg=config(plan={"mode":"discover","allowance":4})
    new=page("Annual report for the current site","report.pdf",period="2026")
    old=dict(new,retrieved="2025-01-05",period="2024",text="Earlier edition")
    engine=lead_simulation.Replay([old,new,dict(new)],cfg)
    assert engine.request({},"extract",dict(urls=[new["url"]],depth="advanced"))==[new,old]
    assert engine.spent==2
    with pytest.raises(provider.Gap,match="two-credit"):
        provider.Tavily.request(None,{},"search",{"depth":"advanced"})


def test_same_content_with_newer_retrieval_reassesses_expired_page():
    stale=page("Am Standort Leipzig arbeiten 120 Mitarbeitende.")
    p=profile(dict(stale,retrieved="2023-02-01"),stale)
    assert facts.analyze(p,config(),DAY)["fields"]["workforce"]["status"]=="Verified"


def test_new_site_search_reopens_expired_same_content():
    from app.research import lead_pages
    before=page("Am Standort Leipzig arbeiten 110 Beschäftigte.","bericht")
    after=dict(before,source="search")
    decision=lead_pages.rank([dict(before,retrieved="2023-02-01"),after],["workforce"],"Leipzig")[0]
    assert decision["score"] and decision["cache"]=="Expired capture"


def test_procurement_profile_distinct_from_recruiting():
    cfg=config(persona="Procurement",plan={"mode":"discover","allowance":7})
    origin=profile(page("Head of Procurement: Grete Beispiel. Einkaufsleiter: Aaron Muster."))
    row=lead_rank.project(origin,facts.analyze(origin,cfg,DAY),cfg,DAY)
    assert row["buyer"] and row["matched"] and not row["authority"]
    assert row["fields"]["buyer"]["role"]=="Head of Procurement"
    assert analyze("Wir suchen einen Head of Procurement: Grete Beispiel.")["fields"]["buyer"]["status"]=="Unknown"


def test_attendance_in_next_sentence_does_not_change_occasional_lunch():
    text="Am Standort Leipzig treffen wir uns gelegentlich zum gemeinsamen Mittagessen. Am Standort Leipzig arbeiten wir regelmäßig vor Ort."
    r=analyze(text)
    assert r["fields"]["meals"]["value"]=="Occasional team meal"


def test_even_reservation_before_deeper_pass():
    from app.research.lead_planning import distribute
    known=[dict(discovery={"directions":4}) for _ in range(5)]
    distribute(known,25,"selective")
    assert [r["ceiling"] for r in known]==[5]*5


def test_reuse_does_not_repeat_exhausted_directions_for_same_corpus():
    from app.research.lead_simulation import Replay
    cfg=config(plan={"mode":"discover","allowance":7})
    source=profile(page("Beispielwerk GmbH · Büro Leipzig · Teststraße 4, 04109 Leipzig · Branche: Maschinenbau. "
                        "Am Standort Leipzig arbeiten 145 Beschäftigte."))
    source["ceiling"]=7
    a=lead_worker.enrich(source,cfg,{},Replay([],cfg))
    assert a["research"]["reserved"]>0
    source["previous_replay"]=a["research"]["replay"]
    b=lead_worker.enrich(source,cfg,{},Replay([],cfg))
    assert not b["research"]["reserved"] and not b["research"]["traffic"]
    c=lead_worker.enrich(source,cfg,{},Replay([page("Beispielwerk GmbH · Büro Leipzig · Am Standort Leipzig haben wir keine Kantine.","leistungen")],cfg))
    assert c["research"]["reserved"]>0
