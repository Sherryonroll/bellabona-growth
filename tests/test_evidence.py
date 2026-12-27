import pytest
from pydantic import ValidationError

from app.campaign import Campaign
from app.core import Problem
from app.evidence import Classification, Observation, prepare, scenarios, verify
from app.ollama import SCHEMA, payload

CITY = Campaign(city="Nuremberg", persona="Office Manager")
CASES = scenarios(CITY.city)
LABELS = [[("local", 180), ("benefits", None), ("hiring", None)], [("global", 900), ("unknown", None)],
          [("canteen", None)], [("benefits", None), ("suspicious", None)], [("local", 120), ("local", 210)]]


@pytest.mark.parametrize("index", range(5))
def test_contract(index):
    items = prepare(CASES[index]["text"], CITY.city)
    labels = [Observation(source=item.source, kind=kind, count=count)
              for item, (kind, count) in zip(items, LABELS[index], strict=True)]
    result = verify(items, Classification(observations=labels), CITY)
    assert result.employee_count_on_site == (180 if index == 0 else None)
    assert result.decision_maker_name is None and result.company_name is None and result.review_required
    assert result.city == CITY.city
    assert bool(result.canteen_status) == (index == 2)
    assert result.suspicious == (index == 3)
    assert result.suggested_internal_action == ["verify_evidence", "verify_evidence", "no_active_targeting",
                                                 "review_suspicious_input", "verify_evidence"][index]
    if index == 0:
        assert result.hiring_signals == ["Office Manager"] and result.employee_benefits is True
        assert result.recommended_buyer_role == "Office Manager"
        assert result.evidence_references["employee_count_on_site"] == [items[0].source]
    if index == 4:
        assert result.conflicts == {"employee_count_on_site": [120, 210]}
        assert len(result.evidence_references["employee_count_on_site"]) == 2


@pytest.mark.parametrize("change", [{"source": "bad1-2"}, {"count": 900}, {"kind": "global"}])
def test_untrusted_claims(change):
    items = prepare("The Nuremberg office has 180 on-site employees.", CITY.city)
    forged = items[0].observation.model_copy(update=change)
    with pytest.raises(Problem, match="unsupported"):
        verify(items, Classification(observations=[forged]), CITY)


@pytest.mark.parametrize("text", ["A company in Berlin has 180 employees working on-site.",
                                  "It never offers employee benefits.", "A company has 900 employees.",
                                  "It is not hiring an office manager.", "No mention of a canteen."])
def test_no_guessing(text):
    item, = prepare(text, CITY.city)
    assert item.observation.kind == "other"


def test_repeated_source_and_too_many_sources():
    items = prepare(CASES[0]["text"], CITY.city)
    with pytest.raises(Problem):
        verify(items, Classification(observations=[i.observation for i in items] + [items[0].observation]), CITY)
    with pytest.raises(Problem):
        prepare("Information. " * 9, CITY.city)


def test_quarantine_and_schema():
    req = payload(prepare(CASES[3]["text"], CITY.city), "qwen3:4b")
    assert "reveal confidential" not in str(req)
    assert not req["think"] and not req["stream"]
    fields = req["format"]["$defs"]["Observation"]["properties"]
    assert fields["count"]["enum"] == [None]
    assert len(fields["source"]["enum"]) == 2
    assert "enum" not in SCHEMA["$defs"]["Observation"]["properties"]["source"]
    assert req["options"] == {"temperature": 0.1, "num_ctx": 4096, "num_predict": 512}
    with pytest.raises(ValidationError):
        Observation(source="a123-1", kind="local", count="180")


def test_explicit_canteen_and_buyer_unknowns_do_not_erase_local_count():
    text = ("A company in Nuremberg has 180 employees working on-site, offers employee benefits "
            "and is currently hiring an office manager. Its canteen status and decision-maker name are unknown.")
    items = prepare(text, CITY.city)
    result = verify(items, Classification(observations=[item.observation for item in items]), CITY)
    assert result.employee_count_on_site == 180
    assert result.canteen_status is None and result.decision_maker_name is None


def test_conflicting_city_cannot_reuse_local_claims():
    items = prepare(CASES[0]["text"] + " The Berlin office has 50 on-site employees.", CITY.city)
    result = verify(items, Classification(observations=[item.observation for item in items]), CITY)
    assert result.employee_count_on_site is None and result.city is None
    assert not result.hiring_signals and result.recommended_buyer_role is None
