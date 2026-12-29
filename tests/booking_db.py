"""Only isolated S7 stage and fictional conversations."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from app.booking.calendar import Calendar
from app.booking.outcome import derive, fixture
from app.booking.routes import Approval, Changes
from app.booking.storage import Store
from app.core import Problem


def blocked(fn,*args):
    try:
        fn(*args)
    except Problem as ex:
        return ex.code
    raise AssertionError("Operation unexpectedly succeeded")


def run():
    db = Store(Calendar(),stage=True)
    scope = (uuid4().hex,uuid4().hex)
    actor = uuid4().hex
    slots = [s["slot"] for s in db.slots(scope) if s["free"]]

    def draft(slot, example="Demo"):
        data = derive(fixture(example,datetime.fromisoformat(slot)), "Office Manager")
        data["_owner"] = actor
        source = uuid4().hex
        uid = db.prepare(scope,source,data)
        assert uid == db.prepare(scope,source,data)
        r = db.get(scope,uid,owner=actor)
        return Approval(id=uid, key=r["key"], revision=r["revision"], approved=True,
                        book=bool(r["proof"]),slot=slot if r["proof"] else None,
                        kind=example if r["proof"] else None)

    a,b = draft(slots[0]),draft(slots[0],"Tasting")
    for other in ((scope[0],uuid4().hex),(uuid4().hex,scope[1])):
        assert blocked(db.get,other,a.id,None,actor) == "missing"
        assert blocked(db.commit,other,a,actor) == "missing"
    assert blocked(db.commit,scope,a,"wrong") == "owner"
    for change in (Changes(attendance=42),Changes(attendance=42,sources={"attendance":2})):
        assert blocked(db.commit,scope,a.model_copy(update={"corrections":change}),actor) == "source"
    for turn in (2, 200):
        invalid = Changes(details={"provider":{"value":"External", "turn":turn}})
        assert blocked(db.commit,scope,a.model_copy(update={"corrections":invalid}),actor) == "source"
    expired = a.model_copy(update={"id":uuid4(),"key":uuid4()})
    with db.connect(scope) as conn:
        conn.execute("""insert into cases(workspace,campaign,id,source,revision,request,expires,payload)
                        select workspace,campaign,%s,%s,revision,%s,clock_timestamp()-interval '1 minute',payload
                        from cases where id=%s""",(expired.id,uuid4().hex,expired.key,a.id))
    assert blocked(db.commit,scope,expired,actor)=="evidence"
    assert blocked(db.commit,scope,a.model_copy(update={"kind":"Tasting"}),actor)=="evidence"
    assert blocked(db.commit,scope,a.model_copy(update={"approved":False}),actor) == "approval"
    assert blocked(db.commit,scope,a.model_copy(update={"revision":uuid4()}),actor) == "stale"
    assert blocked(db.commit,scope,a.model_copy(update={"slot":slots[3]}),actor) == "evidence"
    assert blocked(db.commit,scope,a.model_copy(update={"id":b.id}),actor) == "stale"

    def attempt(cmd):
        try:
            db.commit(scope,cmd,actor)
            return True
        except Problem as ex:
            assert ex.code == "conflict"
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt,(a,b)))
        assert sum(results)==1
        winner = (a,b)[results.index(True)]
        assert all(pool.map(attempt,(winner,winner)))
    assert blocked(db.commit,scope,winner.model_copy(update={"kind":"other"}),actor)=="replay"
    assert blocked(db.get,scope,winner.id,uuid4(),actor)=="key"
    # Lost reply. A new process need only know the original receipt key.
    fresh = Store(Calendar(),stage=True)
    result = fresh.get(scope,winner.id,winner.key,actor)
    assert result["saved"] and result["booking"] and result["action"] and result["summary"]
    with db.connect(scope) as conn:
        for table in ("receipts","outcomes","tasks","appointments"):
            assert conn.execute("select count(*) as n from "+table).fetchone()["n"]==1
    print("PASS scoped isolation, consent gate, stale review, slot race, duplicate requests and recovery")
    c = draft(slots[1],"Tasting")
    original = db.event
    def interrupt(*args):
        if args[-1]=="Internal task created":
            raise OSError("test interrupted transaction")
        return original(*args)
    with patch.object(db,"event",side_effect=interrupt):
        assert blocked(db.commit,scope,c,actor)=="storage"
    assert not db.get(scope,c.id,owner=actor)["saved"]
    with db.connect(scope) as conn:
        for table in ("receipts","outcomes","tasks","appointments"):
            assert not conn.execute("select 1 from "+table+" where id=%s",(c.id,)).fetchone()
    db.commit(scope,c,actor)
    assert db.get(scope,c.id,owner=actor)["status"]=="Simulated tasting booked"
    db.withdraw(scope,c.id,actor)
    assert blocked(db.get,scope,c.id,None,actor)=="missing"
    assert blocked(db.commit,scope,c,actor)=="missing"
    d = draft(slots[2])
    db.withdraw(scope,d.id,actor)
    assert blocked(db.commit,scope,d,actor)=="missing"
    for case in ("Declined","Interested","Covered","Incomplete","Pricing","Discovery","Completed","Verification"):
        cmd = draft(slots[3],case)
        db.commit(scope,cmd,actor)
        r = db.get(scope,cmd.id,owner=actor)
        assert not r["booking"] and not r["qualified"]
        if case=="Verification":
            assert r["status"]=="Verification required"
        assert bool(r["action"]) == (case not in ("Covered","Declined"))
    assert len(db.search(scope,"","",0)["items"])==9
    # Recreate an earlier approved booking in this isolated stage scope.
    past = (datetime.fromisoformat(slots[0])-timedelta(days=7)).isoformat()
    with patch.object(Calendar,"check",return_value=None):
        earlier = draft(past)
        db.commit(scope,earlier,actor)
    assert db.search(scope,"","",0)["items"][0]["id"]==earlier.id
    upcoming = db.search(scope,"","",0,upcoming=True)["items"]
    assert len(upcoming)==1 and upcoming[0]["id"]==winner.id and upcoming[0]["kind"]==winner.kind
    assert not db.search(scope,"","Declined",0,upcoming=True)["items"]
    assert not db.search((scope[0],uuid4().hex),"","",0,upcoming=True)["items"]
    print("PASS upcoming appointments exclude past, unbooked, withdrawn and out-of-scope records")
    print("PASS rollback after task write, withdrawal before and after approval, 8 non-booking dispositions")


if __name__=="__main__":
    run()
