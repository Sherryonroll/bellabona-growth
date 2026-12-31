"""Fictional development cases. The separate private evaluation is not imported here."""
import pytest
from app.campaign import Campaign
from app.evidence import Classification, prepare, verify


def read(text):
    c = Campaign(city="Hamburg",persona="Office Manager")
    items=prepare(text,c.city)
    return verify(items,Classification(observations=[i.observation for i in items]),c)


def test_lunch_and_uncertainty():
    result=read("A company in Hamburg has 250 employees working on-site.\n"
                "It operates its own staff canteen, which provides affordable\nmeals to all employees. "
                "The company reports high satisfaction\nwith its current lunch arrangements and has no plans to\nchange its provider.")
    assert result.employee_count_on_site==250 and result.city=="Hamburg"
    assert result.canteen_status=="present" and result.satisfaction=="satisfied"
    assert result.switching is False and result.suggested_internal_action=="no_active_targeting"
    assert result.evidence_references["switching"]


def test_local_vs_global():
    result=read("A company in Hamburg employs 5,000 people worldwide. Only 15 employees work at its Hamburg office. "
                "The company is currently hiring a Finance Manager.")
    assert (result.employee_count_on_site,result.global_count)==(15,5000)
    assert result.hiring_signals==["Finance Manager"]
    assert result.decision_maker_name is None


def test_unrelated_fields_survive():
    result=read("A company in Hamburg reports that 120 employees work\non-site. Another recent company report states that\n"
                "180 employees work at the same Hamburg location. The company provides subsidised lunches and is looking\n"
                "for a new catering provider. The building is blue.")
    assert result.conflicts=={"employee_count_on_site":[120,180]} and not result.employee_count_on_site
    assert result.switching and result.subsidy and result.city=="Hamburg"
    assert len(result.evidence_references['employee_count_on_site'])==2


def test_explicit_correction_only():
    result=read("Our Hamburg office has 112 employees. Correction: our Hamburg office has 108 employees.")
    assert result.employee_count_on_site==108 and not result.conflicts
    assert len(result.classifications)==2


@pytest.mark.parametrize('text', [
    'We do not employ 40 people in Hamburg.', 'Up to 70 employees could work at the Hamburg site.',
    'The Hamburg site has 72 employees globally.', 'The Hamburg site has 80 employees next year.',
    'The Hamburg site has 70 employees on Tuesdays.', 'We are not hiring a Finance Manager.',
    'Our canteen could reopen soon.', 'Catering services are not subsidised.',
    'Our staff are not planning to use a catering provider.', 'The office in Hamburg has 250 seats.',
    'The Hamburg office has 45.5 employees.', 'Another client may switch lunch providers.'])
def test_non_assertions(text):
    r=read(text)
    assert not r.employee_count_on_site and not r.canteen_status and not r.hiring_signals
    assert not r.external_provider and r.switching is None and not r.subsidy

