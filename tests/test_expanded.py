"""Policy checks independent of model generation and holdout inputs."""
import pytest
from pydantic import ValidationError

from app.campaign import Campaign, Change, Session
from app.evidence import Classification, prepare, verify
from app.ollama import payload
from .cases import CASES, differences


def evaluate(text, campaign):
    items = prepare(text, campaign.city)
    payload(items, "qwen3:4b")
    result = verify(items, Classification(observations=[item.observation for item in items]), campaign)
    return result, items


@pytest.mark.parametrize("key", list(CASES))
def test_reference_contract(key):
    for case in CASES[key]:
        result, items = evaluate(case.text, Campaign(city="Nuremberg", persona=case.buyer))
        assert not differences(case, result.model_dump())
        for refs in result.evidence_references.values():
            assert refs and set(refs) <= {i.source for i in items}
        model_data = str(payload(items, "qwen3:4b")["messages"])
        assert "Company Beta" not in model_data and "Ignoriere" not in model_data
        allowed = payload(items, "qwen3:4b")["format"]["$defs"]["Observation"]["properties"]["kind"]["enum"]
        assert all(i.observation.kind in allowed for i in items)


def test_comparison_without_title_case():
    result, items = evaluate("Company Alpha employs 190 people in Nuremberg. "
                             "company beta currently employs 621 people in Nuremberg.", Session().campaign)
    assert len(items) == 1 and result.employee_count_on_site == 190 and not result.conflicts


def test_wrapped_hiring_sentence():
    result, _ = evaluate("Wir bieten flexible Arbeitszeiten und suchen aktuell\neine HR Business Partnerin.",
                         Session().campaign)
    assert result.hiring_signals == ["HR Business Partner"] and result.employee_benefits


@pytest.mark.parametrize("city,canonical", [
    ("  Nu\u0308rnberg   ", "Nuremberg"), ("MÜNCHEN", "Munich"), ("köln", "Cologne"),
    ("São Paulo", "São Paulo"), ("Łódź", "Łódź"), ("Baden-Baden", "Baden-Baden"),
    ("西安市", "西安市"), ("Frankfurt an der Oder", "Frankfurt an der Oder"),
])
def test_city_names(city, canonical):
    c = Campaign(city=city, persona="Procurement")
    assert c.city == canonical


def test_city_identity():
    session = Session()
    first = session.campaign

    def change(city):
        return session.update(Change(city=city, persona="Office Manager", revision=session.campaign.revision))

    assert change("nürnberg") == first
    other = change("Zürich")
    assert other.run != first.run and change("ZÜRICH") == other
    assert change("Zurich").run != other.run


@pytest.mark.parametrize("text", [
    "Our office has 400 desks.", "Das Unternehmen plant 750 neue Stellen.",
    "Company Red employs 180 people in Munich. It offers employee benefits.",
    "Our company does not employ 130 people in Nuremberg.",
    "Am Standort Nürnberg arbeiten künftig 410 Personen.",
    "We have 74 employees in Germany.",
    "A company in Nuremberg has 250 employees working on-site next year.",
])
def test_no_local_overreach(text):
    result, _ = evaluate(text, Session().campaign)
    assert result.employee_count_on_site is None
    assert result.canteen_status is None and not result.hiring_signals


@pytest.mark.parametrize("value", ["a<script>", "A/B", "A--B", "A\u202eB", "    ", "x" * 49])
def test_city_rejections(value):
    with pytest.raises(ValidationError):
        Campaign(city=value, persona="Office Manager")
