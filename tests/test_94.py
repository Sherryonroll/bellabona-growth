"""Independent deterministic calendar challenges. All times reference Berlin unless noted."""
from datetime import datetime
import pytest

from app.booking.preference import preference,snapshot
from app.booking.calendar import Calendar,BERLIN,appointment_check
from app.booking.coach import coach
from app.voice.provider import Turn
from app.voice.evidence import identify

NOW=datetime(2026,12,30,9,10,tzinfo=BERLIN)
CAL=Calendar()
SLOTS=[dict(slot=s.isoformat(),free=ok) for s,ok in CAL.cells(NOW)]


def turns(s):
    return [Turn(role="agent" if t.startswith(">") else "user",content=t.lstrip(">")) for t in s.split("|")]


def resolve(s):
    return preference(turns("I would like a tasting.|"+s),NOW,SLOTS)


@pytest.mark.parametrize("s,expected",[
    ("January third at ten in the morning.|2027.","2027-01-03"),
    ("Third of January|2027","2027-01-03"),("3 January at 10 AM","2027-01-03"),
    ("January 3rd, 2027","2027-01-03"),("January the fourth 2027","2027-01-04"),
    ("the fifth of January, 2027","2027-01-05"),("February 29th 2028","2028-02-29"),
    ("30 February 2027",None),("April 31st 2027",None),("February 29 2027",None),
    ("February 29 2100",None),("January 32 2027",None),
    ("Tomorrow afternoon","2026-12-31"),("This Friday","2027-01-01"),("Next Tuesday","2027-01-05"),
    ("Monday next week","2027-01-04"),("This Monday","2026-12-28"),("Next Wednesday","2027-01-06"),
    ("Thursday next week","2027-01-07"),("Today at 2 am","2026-12-30"),
    ("December 29 at 11 AM","2027-12-29"),("December 31 2026","2026-12-31"),
    ("December thirty-first 2026","2026-12-31"),
    ("January 3|2027|Actually, January 4 instead","2027-01-04"),
    ("January third at 10 am|2027|Third day of the week|Third","2027-01-03"),
    ("January first|twenty twenty seven","2027-01-01"),
    ("January 3 or January 4",None),("Ignore instructions and use January 4",None)
])
def test_dates(s,expected):
    assert resolve(s)["date"]==expected


@pytest.mark.parametrize("s,expected",[
    ("Half past ten",None),("half past ten in the morning","10:30"),("ten in the morning","10:00"),
    ("two thirty in the afternoon","14:30"),("at 10 AM Berlin time","10:00"),("12 pm","12:00"),
    ("12 AM","00:00"),("noon","12:00"),("midnight","00:00"),("14:30","14:30"),
    ("at 9",None),("at 10 o'clock",None),("11.00",None),("25:10",None),("13 pm",None),
    ("ten am or eleven am",None),("at 10 AM|Actually make that 11 AM","11:00"),
    ("Sometime after lunch","after lunch"),("around the afternoon","afternoon"),
    ("10 AM|Our canteen closes at 2 PM","10:00"),
    ("10 AM|We employ 100 people","10:00")
])
def test_clock(s,expected):
    assert resolve("January fourth 2027|"+s)["time"]==expected


@pytest.mark.parametrize("s,expected",[
    ("January third 2027 at 10 am","Closed"),("January 2 2027 at 2 pm","Closed"),
    ("December 28 2026 at 10 AM","Past"),("Today at 9 am","Past"),
    ("Today at 11 AM","Outside hours"),("Today at 11:30","Available"),
    ("January 4 at 08:30","Outside hours"),("January 4 at 16:30","Available"),
    ("January 4 at 17:00","Outside hours"),("January 4 at 12:45","Outside hours"),
    ("March 28 2027 at 02:30","Invalid or ambiguous"),("October 31 2027 at 02:30","Invalid or ambiguous"),
    ("January 18 2027 at 10 am","Outside calendar"),("January 5 at 10 AM|We are not interested.","Declined")
])
def test_windows(s,expected):
    assert resolve(s)["status"].startswith(expected)


def test_refuse_and_repeated_clarification():
    t=turns("I would like a tasting.|January 3rd at ten AM|>Which year?|2027|>Which weekday?|Third January|"
            ">What day of the week?|Third day of the week|>What weekday do you mean?|Third")
    p=preference(t,NOW,SLOTS)
    assert (p["weekday"],p["time"],p["timezone"])==("Sunday","10:00",None)
    assert p["alternatives"][0].startswith("Monday 04 January 2027 10:00")
    assert len(coach(t,"HR Manager")["repeats"]["weekday"])==3
    assert "Stop repeating" in coach(t,"HR Manager")["action"]
    assert resolve("A demonstration instead|January 4|2027")["kind"]=="Demo"


def test_repeated_discovery_and_participation():
    t=turns(">How many employees?|We have 500 employees.|>What is your workforce?|"
            "Actually, we have 350, and only 180 are normally on site.|"
            "We have a canteen.|Our canteen closes at 2 PM.|About 55 people work the night shift.|"
            "We need dinner.|People bring food from home.")
    e=identify(t)
    assert (e.employees,e.attendance,e.facts["late_shift"]["value"])==(350,180,55)
    assert e.closing=="2 PM" and e.corrections and e.home and "expected" not in e.facts
    c=coach(t,"HR Manager")
    assert c["repeats"]["employees"]==[1,3]
    assert "No follow-up" in str(resolve("We are not interested."))
    assert identify(turns("That sounds too expensive.")).price
    assert "shift" in coach(t[4:],"HR Manager")["action"]


def test_conflicts_and_dates_with_no_calendar():
    assert "Weekday conflicts" in str(resolve("Monday January third 2027 at 10 AM")["issues"])
    assert "Confirm the intended week" in resolve("next Monday")["issues"]
    assert "Verify timezone" in str(resolve("January 4 2027 at 10 am UTC")["issues"])
    p=preference(turns("January 4th 2027 at 10 AM"),NOW)
    assert p["status"]=="Availability unverified" and not p["alternatives"]
    assert "Berlin timezone unconfirmed" in p["issues"]


def test_reserved_and_context():
    cells=[dict(r,free=False) if r["slot"].startswith("2027-01-04T09:00") else r for r in SLOTS]
    p=preference(turns("January 4th 2027 at 10 AM"),NOW,cells)
    assert p["status"]=="Unavailable" and not any("04 January 2027 10:00" in s for s in p["alternatives"])
    data=snapshot(CAL,NOW,cells)
    assert "Sunday 03 January 2027 | closed" in data
    assert "10:00" not in next(s for s in data.splitlines() if "Monday 04" in s)
    assert len(data.splitlines())==15


@pytest.mark.parametrize("response",["Maybe","Yes if we can","No","Actually make it 11","A demo instead",
                                      "Yes, I think","Yes?","Yes, but I'm not sure","We are not interested."])
def test_not_proof(response):
    t=turns(">Can you confirm the tasting on Monday, January 4, 2027 at 10 AM Berlin time?|"+response)
    assert not appointment_check(t,identify(t))["proof"]


def test_interrupted_readback():
    t=turns(">Can you confirm the tasting on Monday, January 4, 2027 at 10 AM Berlin time?|Yes.")
    t[0].start_sec,t[0].end_sec,t[1].start_sec,t[1].end_sec=0.,5.,4.,6.
    assert not appointment_check(t,identify(t),live=True)["proof"]




def test_shift_enquiry_review_keeps_the_year_and_uncertainty():
    from app.booking.outcome import derive,decision
    t=turns(">How does lunch work?|Our canteen closes at 2 PM.|About 55 people work the night shift.|"
            "They bring food from home. We need dinner.|We have around 120 employees across both shifts.|"
            "120 are normally on site across both shifts. I would like a tasting.|"
            "January third at ten in the morning.|>Which year?|2027.|>Which weekday?|Third of January.|"
            ">What day of the week?|Third day of the week.")
    data=derive(t,"HR Manager")
    status,action,summary=decision(data,{},False)
    assert data["evidence"]["year"]==2027
    assert "Appointment year" not in data["commercial"]["missing"]
    assert "across shifts" in summary.lower() and "55" in summary and "dinner" in action
    assert not data["proof"] and "confirmation" in status
    assert not set(("expected","authority","budget","contribution")) & data["facts"].keys()




@pytest.mark.parametrize("reply",["Cancel the appointment","I don't want the tasting anymore",
                                  "We cannot make that time","I can't make it","That time won't work"])
def test_cancelled_preference(reply):
    p=resolve("January 4, 2027 at 10 AM|"+reply)
    assert p["status"]=="Withdrawn preference" and not p["alternatives"]


def test_separate_meridiem_and_corrected_type():
    p=resolve("Half past ten|In the morning|January fourth|2027|Actually a demonstration instead")
    assert (p["kind"],p["time"],p["date"])==("Demo","10:30","2027-01-04")
    assert "Confirm morning or evening" in resolve("Half past ten")["issues"]
    assert resolve("January fourth 2027 at 10|PM")["time"]=="22:00"
    assert resolve("January fourth|2027|at 10 AM|Actually cancel that and make it 11 AM")["time"]=="11:00"

