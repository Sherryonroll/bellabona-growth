"""Synthetic final-turn regressions. No live evidence or identifiers."""
import asyncio
import time
import pytest
import httpx
from app.voice.evidence import identify
from app.voice.provider import Turn, Retell, Result, VoiceError
from app.voice.review import commercial
from app.voice.vault import parse


def facts(*lines):
    return identify([Turn(role="agent" if t.startswith("A:") else "user",
                          content=t.removeprefix("A:")) for t in lines])


def test_spoken_counts_and_correction():
    e = facts("We are based in Bremen and have around a hundred employees.",
              "Actually, let me correct that.", "We have seventy-four employees.",
              "Usually, thirty six people are on site.", "A:That's 90 people, right?")
    assert (e.employees, e.attendance, e.employee_turn, e.attendance_turn) == (74,36,3,4)
    assert e.location == "Bremen" and "100" in e.corrections[0]
    assert not e.participation


def test_fragments_and_meal_counts():
    e = facts("We have uh forty", "seven employees.", "Twenty-six people are usually on-site.",
              "Twelve people order lunch.")
    assert (e.employees,e.attendance,e.participation)==(47,26,12)
    assert facts("A:You have forty employees and twenty onsite.").employees is None
    assert facts("We might have thirty employees.").employees is None


def test_meal_context():
    e = facts("We already have a canteen. Why another supplier?",
              "A:What hours does it cover?", "Our canteen closes at three. We have later shifts.",
              "A:What do those shifts eat?", "They go to restaurants.",
              "A:Do late shifts happen often?", "No.",
              "A:What do regular staff eat?", "They cook themselves. They bring it from home.")
    assert e.canteen and e.canteen_objection and e.closing=="3" and e.infrequent
    assert e.restaurants and e.home and e.cook and not e.price and not e.contribution
    assert not e.gap and "demand" in commercial(e)["opportunity"]


def test_contextual_asr_ambiguity():
    e=facts("We already have a campaign. Why use another supplier?",
            "A:Does the canteen stay open?", "Our campaign closes at four PM, but we have night shifts.")
    assert e.possible_canteen and e.closing=="4 PM" and not e.canteen
    assert not facts("Our marketing campaign closes at four.").possible_canteen
    assert not facts("A:Your canteen closes at two.").canteen


def test_compound_date_overlap_and_year():
    e=facts("I'd be interested in trying a tasting first.",
            "A:Which date for a tasting?", "How about Monday, March eighth at three PM Berlin time?",
            "A:A tasting on Monday, March 8th at three in the afternoon Berlin time. Is that",
            "Yeah.", "A:correct?", "Yeah. Exactly.", "A:Pending in the demo system.")
    assert e.interest==1 and e.date=="Monday, March 8" and e.clock=="3 PM"
    assert e.berlin_turn and e.accepted==7 and not e.demo and e.tasting
    assert not e.year and not e.flagged
    assert facts("A:Would a tasting work?", "Yeah, maybe.").accepted is None
    assert not facts("I am not interested in a tasting.").interest
    assert not facts("I was interested in software testing.").tasting


def test_correction_and_false_confirmation():
    e=facts("A:Tasting on Tuesday at noon?", "Yeah. Exactly.", "A:Do people work in shifts?", "Yeah.")
    assert e.accepted==2
    assert not facts("A:A tasting on Tuesday at noon?", "Yeah.", "Change to Friday.").accepted
    assert not facts("A:Tasting?", "Maybe.", "A:Do you have a kitchen?", "Yeah.").accepted


@pytest.mark.parametrize("host,query",[
    ("d1d33audaiiiuu.cloudfront.net.evil.test","Signature=x&Expires=9999999999&Key-Pair-Id=k"),
    ("d1d33audaiiiuu.cloudfront.net","Signature=x"),
    ("d1d33audaiiiuu.cloudfront.net","Signature=x&Key-Pair-Id=k&Expires=1")])
def test_recording_source_denied(host,query):
    provider=Retell(parse(b"agent_mock\nsynthetic-only-key","f"*64),httpx.MockTransport(lambda req:pytest.fail()))
    with pytest.raises(VoiceError):
        asyncio.run(provider.download(Result(duration_ms=1000,cents=0,turns=[],recording="https://"+host+"/demo.wav?"+query)))


def test_final_snapshot_preserves_overlapping_source_order():
    from app.voice.provider import final_turns
    rows=[dict(role="agent",content="A tasting on Friday at noon?",words=[dict(start=4,end=7)]),
          dict(role="user",content="Yeah.",words=[dict(start=6.9,end=7.1)]),
          dict(role="agent",content="Correct?",words=[dict(start=6.8,end=7.2)]),
          dict(role="user",content="Exactly.",words=[dict(start=7.1,end=7.5)])]
    turns=final_turns(rows)
    assert [t.content for t in turns]==[t["content"] for t in rows]
    assert turns[1].start_sec==6.9 and turns[2].start_sec==6.8
    assert identify(turns).accepted==4
    assert identify(final_turns(rows))==identify(turns)


def test_scoped_signed_stereo():
    from tests.voice_fixture import silent,Chunks
    raw=silent()
    def response(req):
        assert "authorization" not in req.headers
        return httpx.Response(200, stream=Chunks(raw))
    provider=Retell(parse(b"agent_mock\nsynthetic-only-key","f"*64),httpx.MockTransport(response))
    url="https://d1d33audaiiiuu.cloudfront.net/sample.wav?Signature=fixture&Key-Pair-Id=fixture&Expires="+str(int(time.time())+60)
    assert asyncio.run(provider.download(Result(duration_ms=2000,cents=0,turns=[],recording=url)))==raw
