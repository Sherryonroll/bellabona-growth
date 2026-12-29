import time
from types import SimpleNamespace
import pytest

from app.voice.monitor import Transcript
from app.voice.provider import Turn
from app.voice.studio import checks
from app.voice.evidence import identify
from tests.test_voice import fixture_report


@pytest.mark.parametrize("change", [{"memory":True},{"memory_reported":False},{"duration_ms":259000},
    {"duration_ms":None},{"retention_days":None},{"retention_days":7},{"signed_urls":False},
    {"jailbreak_filter":False},{"advice_filter":False},{"external_tools":True},{"webhook":True},
    {"voice":"Changed"},{"end_call_tool":False},{"checked":int(time.time())-86401},
    {"published":True},{"version":1},{"engine_version":1}])
def test_config_drift(change):
    assert checks(fixture_report(**change))


def test_late_snapshot_does_not_restore_stale_words():
    monitor = Transcript()
    creds = SimpleNamespace(key="synthetic_key", agent="agent_private")
    for kind, content in [("updated","65 employees"),("snapshot","100 employees"),("updated",creds.key)]:
        monitor.apply({"type":"transcript_"+kind, "transcripts":[
            dict(id="user_0",role="user",content=content,time_sec=1.2)]}, creds)
    assert monitor.items["user_0"]["content"] == "65 employees"


@pytest.mark.parametrize("first,second", [("We have a canteen.","It's too expensive."),
                                          ("It's too expensive.","We have a canteen.")])
def test_revised_voice_evidence(first,second):
    turns = [Turn(role="user",content=s) for s in ("We have 100 employees.", first, second,
             "Correction, 65 employees.", "Actually 32 people on site.", "Please stop.")]
    report = identify(turns)
    assert report.employees == 65 and report.attendance == 32
    assert report.canteen and report.price and report.refused and report.employee_turn == 4
    assert identify([Turn(role="user",content="We don't have a canteen.")]).canteen is None
    assert identify([Turn(role="agent",content="You have 80 employees.")]).employees is None
