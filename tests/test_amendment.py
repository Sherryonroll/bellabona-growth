"""Independent fictional conversations only."""
from datetime import datetime, timezone

import pytest

from app.booking.outcome import derive, fixture
from app.booking.routes import Changes
from app.voice.evidence import identify
from app.voice.provider import Turn
from app.voice.review import commercial

WHEN = datetime(2028, 3, 8, 11, tzinfo=timezone.utc)


def lines(*texts):
    return [Turn(content=s.lstrip("@"), role="agent" if s.startswith("@") else "user",
                 start_sec=i*5., end_sec=i*5.+4.) for i,s in enumerate(texts)]


@pytest.mark.parametrize("count", ["one forty","one hundred forty","one hundred and forty","two sixty"])
def test_distinct_counts(count):
    e=identify(lines(f"We have about {count} employees. Approximately eighty people on site.",
                     "Seventy-two employees working late shifts.",
                     "Twenty people order lunch.", "Fifteen people would order lunch."))
    assert [e.facts[k]["value"] for k in ("employees","attendance","late_shift","current","expected")]==[
        260 if count=="two sixty" else 140,80,72,20,15]
    assert e.employees==e.facts["employees"]["value"] and e.attendance==80
    assert e.facts["employees"]["approx"]
    assert "how many" not in commercial(e)["question"].lower()


def test_shift_answer():
    e=identify(lines("Usually fifty are on site.", "@How many of those employees work the late shift?",
                     "Approximately twenty six. People."))
    assert e.facts["late_shift"]["value"]==26 and e.attendance==50 and e.employees is None


@pytest.mark.parametrize("s",["At one forty employees go home.", "We pay €1 40 employees.",
    "We have 1 40 employees.", "At 1:40 employees eat.", "March 12 employees start.", "In 2029 employees join.", "On 07/03/2029 employees join.",
    "We pay one forty euros per meal.", "Maybe one forty employees.", "One forty employees or maybe two hundred.", "One or two hundred employees."])
def test_uncertain(s):
    e=identify(lines(s))
    assert not e.employees and not e.attendance


@pytest.mark.parametrize("reply", ["Yes, I confirm.", "Yeah, exactly.", "Yes, that works for me.",
    "Yeah, yeah, I'd like to try a tasting first.", "That sounds good. Let's go ahead with the tasting.",
    "Yeah. I'll be interested in trying a tasting first."])
def test_complete_agreement(reply):
    ts=fixture("Tasting",WHEN)
    ts[-1].content=reply
    assert derive(ts,"Office Manager")["proof"]


@pytest.mark.parametrize("tail",["if possible","but cancel","or maybe later","make it the demo",
    "no","I have to check","unless we move it","actually Thursday","not interested","pending approval"])
def test_full_answer(tail):
    ts=fixture("Tasting",WHEN)
    ts[-1].content="Yeah, yeah, I'd like to try a tasting first. "+tail
    assert not derive(ts,"Office Manager")["proof"]


def test_frequency():
    with pytest.raises(ValueError):
        Changes(details={"frequency":{"turn":1,"value":"20"}})


def test_dialogue():
    d=derive(lines("We already have a canteen.", "@That's great.", "Why use another supplier?",
                   "@Which shifts does your canteen cover?", "The night shift misses lunch.",
                   "@A separate option could fill that gap."),"Office Manager")
    objection=d["objections"][0]
    assert objection["response"]==4 and objection["acknowledged"]==2
    assert objection["solution"]==6 and not objection["resolved"]


def test_reassess_without_rewriting():
    from app.booking.corrections import reassess
    turns=fixture("Recovery",WHEN)
    turns[-1].content="Yeah, yeah, I'd like to try a testing first."
    before=[t.model_dump() for t in turns]
    d,options=reassess(turns,"Office Manager",None,[])
    assert not d["proof"] and len(options)==2
    assert not reassess(turns,"Office Manager",None,[0])[0]["proof"]
    reviewed,_=reassess(turns,"Office Manager",None,[0,1])
    assert reviewed["proof"]["kind"]=="Tasting" and before==[t.model_dump() for t in turns]
    turns[-1].content+=" But only if we can change it."
    assert not reassess(turns,"Office Manager",None,[0,1])[0]["proof"]


def test_timing_after_assent_and_cancellation():
    from app.booking.calendar import proof
    read=fixture("Tasting",WHEN)[-2].content
    turns=lines("@"+read,"Yeah, exactly.","@Thanks.")
    assert proof(turns,identify(turns),live=True)
    turns[-1].start_sec=turns[-2].end_sec-.3
    assert not proof(turns,identify(turns),live=True)
    turns=lines("@"+read,"Yeah, exactly.","Actually please cancel.")
    assert not proof(turns,identify(turns),live=True)


def test_typed_values_and_scope():
    from app.booking.corrections import validate
    from app.core import Problem
    data=derive(lines("Our employer pays three euros per meal.","Staff pay five euros.",
                      "We are on site three days a week."),"Office Manager")
    def check(key,value,turn):
        edit=Changes(details={key:{"value":value,"turn":turn}})
        validate(data,edit.model_dump(exclude_none=True))
    check("contribution","€3",1)
    check("frequency","3 days/week",3)
    with pytest.raises(Problem):
        check("contribution","€5",2)
    with pytest.raises(ValueError):
        check("contribution","3",1)
    with pytest.raises(ValueError):
        check("current","many",1)
    with pytest.raises(ValueError):
        check("frequency","8 days/week",3)
    with pytest.raises(Problem):
        check("frequency","daily",3)
