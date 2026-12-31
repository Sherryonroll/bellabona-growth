"""Fictional provider receipts for crash recovery. No provider, voice account or real recordings."""
from tools.unified import configure
configure(True)
from datetime import datetime,timezone
from pathlib import Path
from uuid import UUID,uuid5
import os

from app.voice import vault
ws=UUID(os.environ["GROWTH_MOCK_ID"])
vault.VAULT=Path("private/acceptance-94-dev")/ws.hex
vault.VAULT.mkdir(parents=True,exist_ok=True)
from app.voice.archive import Archive
from app.voice.provider import SCENARIO,variables,Result,Turn
from app.voice.studio import Studio
from app.booking.routes import campaign_for
from tools.showcase import main
from tests.voice_fixture import silent

scope=(str(ws),campaign_for(str(ws),"bb_s7_stage"))
keys=[uuid5(ws,str(i)) for i in range(4)]
lines=["This is an AI simulation. How do you handle lunch?",
       "Our canteen closes at 2 PM. About 55 people work the night shift.",
       "What do they eat?", "They bring food from home. We need dinner.",
       "How many employees are there?", "We have around 120 employees across both shifts.",
       "How many are on site?", "120 are normally on site across both shifts. I would like a tasting.",
       "When?", "January third at ten in the morning.", "Which year?", "2027.",
       "Which weekday?", "Third of January.", "What day of the week?", "Third day of the week."]
turns=[Turn(role="user" if i%2 else "agent",content=s) for i,s in enumerate(lines)]
stamp=datetime(2026,12,30,12,tzinfo=timezone.utc)
result=Result(turns=turns,recording=None,started=int(stamp.timestamp()*1000),duration_ms=2000,
              cents=0.25,successful=False,end_reason="user_hangup")


class FakeLedger:
    def __init__(self,*identity):
        assert identity==scope

    def attempts(self,key=None):
        out=[]
        for i,k in enumerate(keys):
            if key and k.hex!=key:
                continue
            persona="HR Manager"
            out.append(dict(request=k,created=stamp,call_id="mock_attempt_"+str(i),
                context=dict(origin="live",scenario=SCENARIO,variables=variables(persona),persona=persona,
                    approved=True,simulation=True,version=0,reserved_ms=238000,reserved_cents=100,
                    consent=dict(hosted=True,microphone=True,recording=True)),
                cents=1 if i==0 else None,duration_ms=2000 if i==0 else None))
        return out

    def settle(self,key,call,cents,duration):
        assert (key,call,cents,duration)==(keys[0].hex,"mock_attempt_0",1,2000)


if __name__=="__main__":
    for i,k in enumerate(keys):
        a=Archive(*scope,k.hex)
        if a.ticket.exists():
            continue
        a.checkpoint()
        if i==0:
            a.checkpoint_result(result,False)
            a.store_audio(silent())
        if i==1:
            a.discard()
        if i==2:
            a.checkpoint_result(result.model_copy(update={"turns":[],"cents":None}),False)
    studio=Studio(workspace=lambda:scope[0],snapshot=lambda:("Fixture",None))
    studio.ledger_factory=FakeLedger
    studio.archive_mode=True
    main("unified",emma=studio)

