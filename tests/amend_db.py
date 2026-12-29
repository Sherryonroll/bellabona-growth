"""Isolated random staging workspace. No operator data, microphone or provider calls."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from unittest.mock import patch
from uuid import uuid4

from app.booking.amend import AmendmentService, Case, Proposal, Approval
from app.booking.outcome import derive, fixture
from app.booking.routes import Approval as Initial, Booking, Changes
from app.booking.storage import digest
from app.campaign import Session
from app.core import Problem
from app.voice.studio import Studio
from tests.booking_db import blocked


def run():
    session=Session()
    b=Booking(stage=True)
    b.bind(session)
    scope=b.scope(session)
    actor=digest(session.csrf)
    db=b.store
    assert db.name=="bb_s7_stage"
    service=AmendmentService(b,Studio())
    slots=[s["slot"] for s in db.slots(scope) if s["free"]]

    def draft(slot,save=True):
        data=derive(fixture("Recovery",datetime.fromisoformat(slot)),"Office Manager")
        data["_owner"]=actor
        uid=db.prepare(scope,uuid4().hex,data)
        d=db.get(scope,uid,owner=actor)
        initial=Initial(id=uid,key=d["key"],revision=d["revision"],approved=True,book=False)
        for correction in (Changes(attendance=90,sources={"attendance":3}),
                           Changes(attendance=11,sources={"attendance":1}),
                           Changes(details={"price":{"value":"sensitive","turn":1}})):
            assert blocked(db.commit,scope,initial.model_copy(update={"corrections":correction}),actor)=="source"
        if save:
            db.commit(scope,initial,actor)
        return uid

    def request(uid,book=True):
        cmd=Case(id=uid)
        opened=service.handle(session,cmd)
        assert not opened["view"]["proof"] and opened["fixes"][0]["turn"]==5
        p=Proposal(id=uid,key=opened["key"],fixes=[0],book=book)
        preview=service.handle(session,p)
        assert preview["view"]["proof"] and preview["proposed"]["late_shift"]==30
        return Approval(**p.model_dump(),fingerprint=preview["fingerprint"],approved=True,
                        reason="Verified synthetic wording.",listened=False)

    def history(uid):
        with db.connect(scope) as conn:
            return [conn.execute("select * from "+table+" where id=%s",(uid,)).fetchall()
                    for table in ("cases","receipts","outcomes","tasks","appointments","amendments")]

    uid=draft(slots[0])
    before=history(uid)
    other=Session(workspace=session.workspace)
    b.bind(other)
    assert blocked(service.handle,other,Case(id=uid))=="owner"
    assert blocked(service.handle,session,Case(id=draft(slots[0],False)))=="missing"
    first=request(uid,False)
    superseded=request(uid,False)
    assert blocked(service.handle,session,first.model_copy(update={"book":True}))=="approval"
    assert blocked(service.handle,session,first.model_copy(update={"approved":False}))=="approval"
    assert blocked(service.handle,session,first.model_copy(update={"fixes":[8]}))=="source"
    assert service.handle(session,first)==1
    assert service.handle(session,first)==1
    assert blocked(service.handle,session,first.model_copy(update={"reason":"Changed the reason."}))=="replay"
    assert blocked(service.handle,session,superseded)=="stale"
    assert history(uid)[:4]==before[:4]
    expire=request(uid)
    service.windows[expire.key].deadline=0
    assert blocked(service.handle,session,expire)=="stale"
    a,c=request(uid),request(uid)
    with patch.object(db,"event",side_effect=OSError("interrupted")):
        assert blocked(service.handle,session,a)=="storage"
    assert not history(uid)[4] and len(history(uid)[5])==1
    occupied=request(draft(slots[0]))
    def submit(cmd):
        try:
            return service.handle(session,cmd)
        except Problem as ex:
            return ex.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(submit,(a,c)))
        assert sorted(map(str,results))==["2","closed"],results
        winner=(a,c)[results.index(2)]
        assert list(pool.map(submit,(winner,winner)))==[2,2]
    assert blocked(service.handle,session,occupied)=="evidence"
    after=history(uid)
    assert before[:4]==after[:4] and list(map(len,after[4:]))==[1,2]
    r=service.status(session,uid)
    assert r["action"]!=before[3][0]["action"] and r["original"]["status"]=="Verification required"
    assert r["booking"] and r["amendments"][-1]["version"]==2
    assert db.search(scope,"",r["status"],0,True)["items"][0]["action"]==r["action"]
    db.withdraw(scope,uid,actor)
    assert blocked(service.handle,session,winner)=="missing" and not history(uid)[5]
    print("PASS unrelated citations, auth, immutable original, approval binding, expiry, races, retries, rollback, occupied slot, task projection and withdrawal")


if __name__=="__main__":
    run()
