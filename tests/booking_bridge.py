"""Exercise the hosted-outcome boundary with synthetic data. No provider or media input."""
import asyncio
from pathlib import Path
import tempfile
import time
from unittest.mock import patch
from uuid import uuid4
from datetime import datetime

import httpx

from app.booking.routes import Booking
from app.booking.outcome import fixture
from app.campaign import Session
from app.main import create_app
from app.voice.archive import Archive
from app.voice.studio import Studio, Outcome, Consent, Review
from app.voice.provider import Result
from app.voice.evidence import identify
from app.voice.review import commercial
from tests.voice_fixture import silent


class SyntheticBridge(Studio):
    emulate = False

    @property
    def hosted(self):
        return self.emulate

    @property
    def origin(self):
        return "live" if self.emulate else "locked"


async def run(folder, recover=False):
    actor = Session()
    booking = Booking(stage=True, practice=False)
    booking.bind(actor)
    assert booking.store.name == "bb_s7_stage"
    s = SyntheticBridge(lambda:actor.workspace)
    app = create_app(booking=booking,voice=s)
    s.emulate = True
    key,token = uuid4().hex,uuid4().hex
    app.state.access.sessions[key]=actor
    client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",51010)),
        base_url="http://127.0.0.1:8765",cookies={"growth_session":key},
        headers={"Origin":"http://127.0.0.1:8765","X-CSRF-Token":actor.csrf})
    async def api(name,body,code=200):
        res=await client.post("/api/v1/booking/"+name,json=body)
        assert res.status_code==code,(name,res.status_code)
        return res
    async with client:
        slots=(await api("availability",{})).json()
        slot=next(s["slot"] for s in slots if s["free"])
        turns=fixture("Demo",datetime.fromisoformat(slot))
        for i,t in enumerate(turns):
            t.start_sec=i*3.0
            t.end_sec=i*3.0+2
        e=identify(turns)
        scope=booking.scope(actor)
        consent=Consent(review=token, microphone=True, hosted=True, recording=True)
        outcome=Outcome(workspace=scope[0],campaign=scope[1],call_id="call_fixture",origin="live",
                        commercial=commercial(e),persona="Office Manager",consent=consent,agent_version=0,
                        duration_ms=60000,evidence=e,estimated_cents=11.,cost_cents=10.,recording_available=True)
        archive=Archive(*scope,token,folder=folder)
        archive.checkpoint()
        result=Result(duration_ms=60000,cents=10.,turns=turns,recording=None)
        archive.save(outcome.model_dump(),result)
        wav=silent(seconds=60 if recover else 2)
        archive.store_audio(wav)
        original=(archive.notes.read_bytes(),archive.recording.read_bytes())
        item=Review(s.owner(actor),actor.campaign.revision,outcome.persona,None,time.monotonic()+300,
                    consumed=True,call_id=outcome.call_id,consent=consent,archive=archive,outcome=outcome,result=result)
        s.reviews[token]=item
        await api("prepare",{"review":token},403)  # Saved review can never be promoted.
        item.report=object()
        draft=(await api("prepare",{"review":token})).json()
        assert draft["proof"]["slot"]==slot and draft["playable"] and token not in str(draft)
        assert draft["turns"]==[] and "_archive" not in draft and "call_fixture" not in str(draft)
        body={k:draft[k] for k in ("id","revision","key")}
        body.update(approved=True,book=True,slot=slot,kind="Demo")
        if recover:
            body.update(book=False,slot=None,kind=None)
            saved=(await api("confirm",body)).json()
            lookup={"id":saved["id"]}
            await api("amend/open",lookup,403)
            # Simulate the separately authenticated local archive launch in another session.
            s.emulate=False
            s.reviews.clear()
            booking.amendments=True
            other=Session(workspace=actor.workspace)
            booking.bind(other)
            app.state.access.sessions[key]=other
            client.headers["X-CSRF-Token"]=other.csrf
            await api("amend/open",lookup,403)
            s.saved_grant=("a"*24,archive,outcome,result)
            s.deadline=time.monotonic()+300
            grant=await client.post("/api/v1/voice/saved",json={"code":"a"*24})
            assert grant.status_code==200
            assert (await api("status",lookup)).json()["can_amend"]
            opened=(await api("amend/open",lookup)).json()
            assert opened["recorded"] and opened["turns"][-1]["start_sec"] and token not in str(opened)
            window=dict(**lookup,key=opened["key"])
            await api("amend/preview",dict(**window,slot=slot),422)
            proposal=dict(**window,book=True)
            preview=(await api("amend/preview",proposal)).json()
            decision=dict(**proposal,reason="Verified both channels of fixture",approved=True,
                          listened=True,fingerprint=preview["fingerprint"])
            await api("amend/approve",decision,409)
            audio=await api("amend/audio",window)
            assert audio.content==wav and audio.headers["cache-control"]=="no-store"
            await api("amend/approve",{**decision,"listened":False},409)
            app.state.access.sessions[key]=actor
            client.headers["X-CSRF-Token"]=actor.csrf
            await api("amend/audio",window,403)
            await api("amend/approve",decision,403)
            app.state.access.sessions[key]=other
            client.headers["X-CSRF-Token"]=other.csrf
            final=(await api("amend/approve",decision)).json()
            assert final["booking"] and final["id"]==saved["id"] and final["starts"]==slot
            assert (await api("amend/approve",decision)).json()["booking"]==final["booking"]
            assert original==(archive.notes.read_bytes(),archive.recording.read_bytes())
            assert (await client.post("/api/v1/voice/discard",json=grant.json())).status_code==422
            assert original==(archive.notes.read_bytes(),archive.recording.read_bytes())
            assert (await client.post("/api/v1/voice/discard",json={**grant.json(),"confirmation":"withdraw-and-delete"})).status_code==200
            await api("status",lookup,404)
            await api("amend/open",lookup,404)
            print("PASS synthetic saved-grant recovery, scoped playback, explicit listening, immutable archive, retry, withdrawal")
            return
        result.turns[-1].content="Maybe."
        await api("confirm",body,409)
        result.turns[-1].content="Yes, I confirm."
        saved=(await api("confirm",body)).json()
        assert saved["booking"] and saved["review_state"]=="reviewed"
        assert saved["cost_cents"]==10 and saved["duration_ms"]==60000
        assert original==(archive.notes.read_bytes(),archive.recording.read_bytes())
        assert outcome.booking=="none" and not outcome.qualified
        lookup={"id":saved["id"]}
        audio=await api("recording",lookup)
        assert audio.content==wav and audio.headers["cache-control"]=="no-store"
        other=Session(workspace=actor.workspace)
        booking.bind(other)
        app.state.access.sessions[key]=other
        client.headers["X-CSRF-Token"]=other.csrf
        await api("recording",lookup,403)
        app.state.access.sessions[key]=actor
        client.headers["X-CSRF-Token"]=actor.csrf
        res=await client.post("/api/v1/voice/discard",json={"review":token,"confirmation":"withdraw-and-delete"})
        assert res.status_code==200
        await api("status",lookup,404)
        await api("recording",lookup,404)
        assert not archive.recording.exists() and not archive.notes.exists()
        assert not (await api("search",{})).json()["items"]
    print("PASS immutable v2 evidence, stale transcript rejection, review-only denial, authenticated local stereo, withdrawal and CRM removal")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        with patch("app.booking.storage.Archive",lambda **kw:Archive(**kw,folder=Path(folder))):
            asyncio.run(run(Path(folder)))
            asyncio.run(run(Path(folder),True))
