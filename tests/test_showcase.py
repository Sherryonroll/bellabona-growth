"""Private rehearsal boundaries are independent of what a button displays."""
import pytest

from tools.showcase import permitted
from tools.saved_case import allowed
from app import demo_paths


@pytest.mark.parametrize("mode", ["review","creative","practice"])
def test_no_provider_or_research_mutations(mode):
    for path in ["voice/sessions", "voice/discard", "research/engine", "research/run/control",
                 "research/run/handoff", "crm/move"]:
        assert not permitted(mode, "POST", "/api/v1/" + path)
    assert not permitted(mode, "DELETE", "/api/v1/creative")


def test_rehearsal_separates_writes():
    for path,owner in [("outreach","practice"),("booking/confirm","practice"),("creative","creative")]:
        assert [mode for mode in ("review","practice","creative")
                if permitted(mode, "POST", "/api/v1/" + path)] == [owner]


def test_archive_is_read_only():
    for name in ["booking/confirm", "booking/amend/approve", "booking/practice",
                 "booking/withdraw", "voice/discard", "voice/sessions", "voice/review", "crm/move"]:
        assert not allowed("POST","/api/v1/"+name)
    assert allowed("POST","/api/v1/voice/recording")
    assert allowed("POST","/api/v1/booking/status")
    assert not allowed("GET","/research")


def test_resources_deny_operational_data_in_rehearsal(monkeypatch):
    monkeypatch.setattr(demo_paths,"_ENABLED",True)
    monkeypatch.setattr(demo_paths,"_SAVED",False)
    for name in ("bb_s7","bb_s8","bb_s81","retell","../bb_s3"):
        with pytest.raises(ValueError):
            demo_paths.resource(name)
    monkeypatch.setattr(demo_paths,"_SAVED",True)
    with pytest.raises(ValueError):
        demo_paths.resource("bb_s7_stage")

