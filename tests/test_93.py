"""Focused regressions for private operator workflows. No model or service calls."""
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core import Problem
from app.creative.catalog import example
from app.crm import Filter, listing
from app.outreach.practice import COPY, private_copy, render
from app.workplace import closing, conditions, normalize_site
from tools.concepts import angles, validate


def test_finance_example():
    assert example(SimpleNamespace(people=200,rate=60,cents=400)) == dict(
        meals=120,day=48000,four=192000,high=224000,delta=32000)
    other=example(SimpleNamespace(people=200,rate=70,cents=400))
    assert (other["meals"],other["day"])==(140,56000)


def test_descriptor_preserves_uncertainty():
    assert normalize_site("a manufacturing firm has about sixty employees")=="a company has about sixty employees"
    assert normalize_site("a possible employer has no staff")=="a possible employer has no staff"
    assert conditions("wir arbeiten hybrid")=="hybrid"
    assert conditions("the canteen closes at 2 pm")=="hours"
    assert conditions("the canteen never closes at 2 pm") is None
    assert conditions("night shift workers have complained about poor meal options")=="complaint"
    assert conditions("wir möchten den anbieter nicht wechseln")=="retain"


@pytest.mark.parametrize("time,value",[("12 pm","12:00"),("12 am","00:00"),("14:01 Uhr","14:01"),
                                        ("0 pm",None),("30:00",None),("8",None)])
def test_clock_time(time,value):
    assert closing(time)==value


def test_receipt_is_exact_and_parameterized():
    receipt=str(uuid4())
    sql,params=listing(Filter(search=receipt))
    assert "e.receipt=%s::uuid" in sql and receipt not in sql and params[0]==receipt
    assert "strpos" in listing(Filter(search="Demo"))[0]


def test_natural_questions_and_rejected_claims():
    row=dict(company="Birke Demo",id=1)
    records=[row,dict(company="Pappel Demo",id=2)]
    private_copy("Budget","Guten Tag,\n\nwie planen Sie das Budget für Birke Demo? Wäre ein Beispiel sinnvoll?",row,records)
    for invalid in ("Pappel Demo","We guarantee lunch.","Save 30%","https://example.test","<svg>","Hello Alice"):
        with pytest.raises(Problem):
            private_copy("",invalid,row,records)


def test_buyer_and_step_have_different_wording():
    for step in range(6):
        for en in (True,False):
            versions=[[render({},role,step,pick,en,"Sample Demo")[1] for role in COPY] for pick in (0,1)]
            assert all(a!=b for a,b in zip(*versions))
            if step in (0,1,4,5):
                assert len(set(versions[0]))==len(COPY)


def test_brief_and_hook_checks():
    brief=SimpleNamespace(objective="Plan lunch",pain="Evening shift",count=2,buyer="HR Manager",
                          language="en-GB",format="Static",city="Hamburg")
    assert angles(brief)==["shift","seat"]
    brief.pain="Budget"
    assert angles(brief)[0]=="budget"
    hook="How do teams plan lunch on busy days?"
    validate(hook,brief,[])
    for rejected in (hook,"Team lunch is free!","Wie plant das Team die Pause?"):
        with pytest.raises(Problem):
            validate(rejected,brief,[hook])

