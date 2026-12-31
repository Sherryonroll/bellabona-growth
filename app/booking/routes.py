"""Only an explicit assessment launcher can add scheduling to a pilot session."""
import asyncio
import re
from datetime import datetime
from uuid import UUID, uuid5
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator

from ..core import Problem
from ..voice.provider import Persona
from ..voice.studio import Receipt
from ..voice.vault import VoiceError
from .calendar import Calendar
from .outcome import Example, derive, fixture
from .storage import Store, digest


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Practice(Input):
    example: Example | Literal["Recovery"]
    slot: str | None = Field(default=None, max_length=40)
    persona: Persona
    attempt: UUID


class Lookup(Input):
    id: UUID
    key: UUID | None = None


class Revision(Input):
    value: str = Field(min_length=1,max_length=96,pattern=r"^[\p{L}\p{N}€][\p{L}\p{N}€ .,'’&()/–-]*$")
    turn: StrictInt = Field(ge=1,le=300)

    @field_validator("value")
    @classmethod
    def commercial_only(cls, value):
        if re.search(r"\b(?:book\w*|reserv\w*|confirm\w*|appointment\w*|agreed|accepted|qualified|"
                     r"schedule\w*|https?|www|ignore|instructions?)\b|\d{7}|[a-z]+\.\w{2,}", value, re.I):
            raise ValueError("Use a commercial observation only.")
        return value.strip()


Editable=Literal["late_shift","expected","current","frequency","arrangement","provider","satisfaction","pain","cuisine","meal",
                 "price","contribution","employee_share","budget","interest","objection","next"]


class Changes(Input):
    sources: dict[Literal["employees","attendance"],StrictInt] | None = None
    details: dict[Editable,Revision] | None = None
    @field_validator("details")
    @classmethod
    def typed(cls, edits):
        for name,edit in (edits or {}).items():
            if name not in ("late_shift","current","expected") and re.search(r"\b20\d\d\b",edit.value):
                raise ValueError("No manual years.")
            if name=="frequency" and not re.fullmatch(r"daily|[1-7] days/week",edit.value):
                raise ValueError("Choose daily or days per week.")
            if name in ("current","expected","late_shift") and not re.fullmatch(r"[1-9]\d{0,5}",edit.value):
                raise ValueError("Use a positive whole number of people.")
            if name in ("budget","contribution","employee_share") and not re.fullmatch(
                    r"€\d{1,3}(?:[.,]\d\d)?(?:–\d{1,3}(?:[.,]\d\d)?)?",edit.value):
                raise ValueError("Use the cited amount in euros for the selected payer.")
        return edits

    employees: StrictInt | None = Field(default=None, ge=1, le=999999)
    attendance: StrictInt | None = Field(default=None, ge=0, le=999999)


class Approval(Input):
    id: UUID
    key: UUID
    revision: UUID
    approved: StrictBool
    book: StrictBool
    slot: str | None = Field(default=None, max_length=40)
    kind: str | None = Field(default=None, max_length=12)
    corrections: Changes = Field(default_factory=Changes)


class Search(Input):
    term: str = Field("",max_length=100)
    status: str = Field("",max_length=48)
    upcoming: StrictBool = False
    page: StrictInt = Field(0,ge=0,le=49)


def campaign_for(workspace, database):
    return uuid5(UUID(workspace), "booking-v1-"+database).hex


class Booking:
    def __init__(self, *, stage=False, practice=True, amendments=False):
        self.amendments = amendments
        self.practice = practice
        self.store = Store(Calendar.configured(),stage)

    def bind(self, session):
        # A returning authenticated pilot can reopen this dedicated assessment run.
        # Campaign switches never silently bind the new run to old decisions.
        run = campaign_for(session.workspace,self.store.name)
        session.campaign = session.campaign.model_copy(update={"run":run})
        session.booking_scope = (session.workspace, run, session.campaign.revision)

    @staticmethod
    def scope(session):
        identity = (session.workspace, session.campaign.run, session.campaign.revision)
        if getattr(session,"booking_scope",None) != identity:
            raise Problem(403,"scope","Reopen the original private assessment launcher.")
        session.verify(identity[2])
        return identity[:2]

    @staticmethod
    def version(item):
        if not item.outcome or not item.result or item.withdrawn or not (item.report or getattr(item,'resumed',False)) or not item.archive:
            raise Problem(409,"closed","Open the original completed assessment.")
        item.archive.require_consent()
        return digest([item.outcome.model_dump(),[t.model_dump() for t in item.result.turns]])

    def router(self, studio):
        router = APIRouter(prefix="/api/v1/booking")
        store = self.store
        from .amend import AmendmentService
        service = AmendmentService(self,studio)
        service.install(router)

        @router.post("/availability")
        def availability(request: Request):
            return store.slots(self.scope(request.state.session))

        @router.post("/practice")
        def practice(request: Request, body: Practice):
            session = request.state.session
            scope = self.scope(session)
            if not self.practice:
                raise Problem(403,"mode","Open the synthetic rehearsal server.")
            slot = None
            if body.example in ("Demo","Tasting","Recovery"):
                if not any(s["free"] and s["slot"] == body.slot for s in store.slots(scope)):
                    raise Problem(409,"slot","Choose an available slot for the role-play.")
                slot = datetime.fromisoformat(body.slot)
            market=getattr(request.state,"market",None)
            data = derive(fixture(body.example,slot,market["city"] if market else "Nuremberg"),body.persona)
            if market:data["scenario_market"]=market
            data["_owner"] = digest(session.csrf)
            source = digest([scope,session.csrf,str(body.attempt)])
            uid = store.prepare(scope,source,data)
            return store.get(scope,uid,owner=digest(session.csrf))

        @router.post("/prepare")
        async def prepare(request: Request, body: Receipt):
            session = request.state.session
            scope = self.scope(session)
            async with studio.lock:
                item = studio.find(session,body.review)
                outcome = item.outcome
                resumed=getattr(item,"resumed",False) and getattr(studio,"archive_mode",False)
                if (self.practice or not (resumed or (studio.hosted and studio.origin=="live" and item.report))
                        or not outcome or not item.result or item.withdrawn or not item.archive
                        or item.archive.scope != dict(workspace=scope[0],campaign=scope[1],request=body.review)
                        or outcome.consent.review != body.review or outcome.origin != "live"
                        or (outcome.workspace,outcome.campaign) != scope or outcome.call_id != item.call_id
                        or not all((outcome.consent.recording,outcome.consent.microphone,outcome.consent.hosted))):
                    raise Problem(403,"mode","Only a new, completed and consented assessment can be reviewed.")
                data = derive(item.result.turns,outcome.persona,live=outcome)
                data["_archive"] = item.archive.scope
                data["_version"] = self.version(item)
                data["_owner"] = digest(session.csrf)
                if resumed and data.get("proof"):
                    # Re-opening an unprepared recording cannot start a fresh agreement window.
                    data["blocked"]="Archived preference only. A new readback is required."
                uid = await asyncio.to_thread(store.prepare,scope,digest(item.archive.scope),data,resume=resumed)
                return await asyncio.to_thread(store.get,scope,uid,owner=digest(session.csrf))

        @router.post("/confirm")
        async def confirm(request: Request, body: Approval):
            session = request.state.session
            async with studio.lock:
                scope = self.scope(session)
                owner = digest(session.csrf)
                if not self.practice:
                    token, version = await asyncio.to_thread(store.authorized_review,scope,body.id,owner)
                    if self.version(studio.find(session,token)) != version:
                        raise Problem(409,"stale","The original conversation changed. Review it again.")
                await asyncio.to_thread(store.commit,scope,body,owner)
                # Re-read over a different connection after the commit has returned.
                self.scope(session)
                return await asyncio.to_thread(store.get,scope,body.id,body.key,owner)

        @router.post("/status")
        def status(request: Request, body: Lookup):
            session = request.state.session
            return service.status(session,body.id,body.key)

        @router.post("/recording")
        async def recording(request: Request, body: Lookup):
            session = request.state.session
            async with studio.lock:
                scope = self.scope(session)
                token, version = await asyncio.to_thread(store.authorized_review,scope,body.id,digest(session.csrf))
                item = studio.find(session,token)
                if self.version(item)!=version:
                    raise Problem(409,"stale","Evidence changed.")
                try:
                    audio = await asyncio.to_thread(item.archive.read_audio)
                except (OSError,VoiceError):
                    raise Problem(404,"audio","Load private playback in the original Voice Studio session first.") from None
                studio.find(session,token)
                item.archive.require_consent()
                return Response(audio, media_type="audio/wav")

        @router.post("/search")
        def search(request: Request, body: Search):
            return store.search(self.scope(request.state.session),body.term,body.status,body.page,body.upcoming)

        @router.post("/withdraw")
        def withdraw(request: Request, body: Lookup):
            session = request.state.session
            scope = self.scope(session)
            if not self.practice:
                raise Problem(403,"mode","Use the original Voice Studio consent controls.")
            store.withdraw(scope,body.id,owner=digest(session.csrf))
            return {"removed":True}

        return router
