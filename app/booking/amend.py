"""One fresh, operator-bound review of an existing decision. No provider access."""
import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
import io
import time
from uuid import UUID, uuid4
import wave

from fastapi import Request, Response
from pydantic import Field, StrictBool, StrictInt

from ..core import Problem
from ..voice.provider import Turn
from ..voice.vault import VoiceError
from .corrections import choices, proposed_view, reassess, values
from .routes import Input, Changes
from .storage import check_available, digest, protect, reveal


class Case(Input):
    id: UUID


class Window(Case):
    key: UUID


class Proposal(Window):
    fixes: list[StrictInt] = Field(default_factory=list,max_length=32)
    corrections: Changes = Field(default_factory=Changes)
    book: StrictBool = False


class Approval(Proposal):
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    reason: str = Field(min_length=8,max_length=350)
    approved: StrictBool
    listened: StrictBool


@dataclass
class Grant:
    owner: str
    case: UUID
    version: int
    expires: datetime
    deadline: float
    source: str
    loaded: bool = False
    preview: str | None = None


class AmendmentService:
    def __init__(self, booking, studio):
        self.booking, self.studio, self.store = booking, studio, booking.store
        self.windows = {}

    def status(self,session,uid,key=None):
        scope=self.booking.scope(session)
        owner=digest(session.csrf)
        record=self.store.get(scope,uid,key,owner)
        if record.get("amendments_ready") and not record["booking"]:
            with self.store.connect(scope) as db:
                _,data=self.store.case(db,uid)
                try:
                    self.owner(session,scope,data,owner)
                    record["can_amend"]=not data["stopped"]
                except Problem:
                    record["can_amend"]=False
        return record

    def owner(self, session, scope, data, actor):
        if self.booking.practice and data["origin"]=="synthetic" and data["_owner"]==actor:
            return None
        if self.booking.amendments and data["origin"]=="live" and (not self.studio.adapter or (
                getattr(self.studio,"inline",False) and self.studio.used and not self.studio.active)):
            for token,item in list(self.studio.reviews.items()):
                if (item.report is not None or not item.archive or item.withdrawn
                        or item.owner!=(scope[0],scope[1],session.csrf)
                        or item.archive.scope!=data["_archive"]):
                    continue
                self.studio.find(session,token)
                item.archive.require_consent()
                o=item.outcome
                if (o and item.result and not self.studio.hosted and o.origin=="live" and (o.workspace,o.campaign)==scope
                        and o.consent.review==item.archive.scope["request"]
                        and all((o.consent.hosted,o.consent.recording,o.consent.microphone))
                        and o.call_id==item.call_id and (o.recording_available or (item.resumed and item.archive.recording.is_file()))
                        and digest([o.model_dump(),[t.model_dump() for t in item.result.turns]])==data["_version"]):
                    return item
        raise Problem(403,"owner","Unlock this original recording in the private amendment launcher.")

    def handle(self,session,cmd,*,audio=False):
        scope=self.booking.scope(session)
        actor=digest(session.csrf)
        saving=isinstance(cmd,Approval)
        with self.store.connect(scope) as db:
            row,data=self.store.case(db,cmd.id,lock=saving)
            item=self.owner(session,scope,data,actor)
            if not self.store.migrated(db):
                raise Problem(409,"schema","Local amendment storage is not enabled.")
            old=db.execute("""select o.summary,o.status,o.reviewed,t.action,a.booking,r.fingerprint,
                         clock_timestamp() as stamp from outcomes o join receipts r using(id)
                         left join tasks t using(id) left join appointments a using(id)
                         where o.id=%s""",(cmd.id,)).fetchone()
            if not old:
                raise Problem(409,"missing","Save the initial review first.")
            revisions=self.store.revisions(db,cmd.id)
            approval=digest([actor,cmd.model_dump(mode="json")])
            if saving:
                for rev in revisions:
                    if rev["request"]==cmd.key:
                        if rev["fingerprint"]!=approval:
                            raise Problem(409,"replay","This approval key already has a different decision.")
                        return rev["version"]
            if old["booking"] or data["stopped"]:
                raise Problem(409,"closed","Booked or declined cases cannot be reopened for recovery.")
            body=reveal(old["summary"])
            initial=dict(**body,status=old["status"],action=old["action"])
            previous=revisions[-1]["view"] if revisions else {**data,**initial}
            turns=item.result.turns if item else [Turn(**t) for t in data["turns"]]
            wav=item.archive.read_audio() if item else None
            if item:
                with wave.open(io.BytesIO(wav),"rb") as sound:
                    seconds=sound.getnframes()/sound.getframerate()
                    if (sound.getnchannels()!=2 or abs(seconds-item.result.duration_ms/1000)>1
                            or len(sound.readframes(sound.getnframes()))!=sound.getnframes()*2*sound.getsampwidth()):
                        raise Problem(409,"audio","A complete two-channel recording is required.")
            source=digest([str(row["revision"]),old["fingerprint"],data.get("_version",data["turns"]),
                           sha256(wav).hexdigest() if wav else None])
            now=old["stamp"]
            if isinstance(cmd,Window):
                key=cmd.key
                grant=self.windows.get(key)
                if (not grant or (grant.case,grant.owner,grant.source)!=(cmd.id,actor,source)
                        or grant.version!=len(revisions) or grant.deadline<=time.monotonic() or grant.expires<=now):
                    raise Problem(409,"stale","Review expired or changed. Reopen the current record.")
            else:
                key=uuid4()
                grant=Grant(actor,cmd.id,len(revisions),now+timedelta(minutes=10),time.monotonic()+600,source)
                self.windows={k:v for k,v in self.windows.items() if v.deadline>time.monotonic()}
                if len(self.windows)>=128:
                    raise Problem(429,"busy","Too many open reviews. Wait for older reviews to expire.")
                self.windows[key]=grant
            if audio:
                if not wav:
                    raise Problem(404,"audio","Synthetic examples have no audio.")
                grant.loaded=True
                return Response(wav,media_type="audio/wav")
            proposal=cmd if isinstance(cmd,Proposal) else Proposal(id=cmd.id,key=key)
            revised,fixes=reassess(turns,data["persona"],item.outcome if item else None,proposal.fixes)
            proof=revised["proof"]
            blocked=None
            if proof:
                slot=datetime.fromisoformat(proof["slot"])
                try:
                    check_available(db,self.store.calendar,slot)
                except Problem as ex:
                    blocked=ex.message
            changes=proposal.corrections.model_dump(exclude_none=True)
            refs={n for f in revised["facts"].values() for n in f["turns"]}
            for objection in revised["objections"]:
                refs.update(objection["refs"])
            refs.update(fixes[i]["turn"] for i in proposal.fixes)
            refs.update(changes.get("sources",{}).values())
            refs.update(edit["turn"] for edit in changes.get("details",{}).values())
            if proof:
                refs.update([proof["agreement"],proof["readback"]])
                if proof["readback"]>1:
                    refs.add(proof["readback"]-1)
            evidence=[dict(turn=n,start=t.start_sec,end=t.end_sec) for n,t in enumerate(turns,1) if n in refs]
            missing_timing=bool(item) and any(e["start"] is None or e["end"] is None or not
                            0<=e["start"]<e["end"]<=seconds+.15 for e in evidence)
            if missing_timing:
                blocked="Missing or incomplete recording timestamps."
            if proposal.book and (blocked or not proof):
                raise Problem(409,"evidence",blocked or "Complete readback and clear agreement required.")
            view=proposed_view(revised,changes,proposal.book)
            previous_values=values(previous,previous["changes"])
            proposed_values=values(view,changes)
            fields=proposal.model_dump(mode="json",include=set(Proposal.model_fields))
            fp=digest([source,actor,str(grant.expires),grant.version,fields,view,previous_values,evidence])
            if not saving:
                grant.preview=fp
                return dict(key=key,expires=grant.expires,version=grant.version+1,
                            original=dict(**initial,facts=data["facts"]),previous=previous_values,
                            proposed=proposed_values,choices=choices(revised),view=view,fixes=fixes,
                            fingerprint=fp,blocked=blocked,evidence=evidence,recorded=bool(item),
                            turns=[t.model_dump() for t in turns])
            if (not cmd.approved or len(cmd.reason.strip())<8 or fp!=cmd.fingerprint
                    or grant.preview!=fp or (item and (not grant.loaded or not cmd.listened))):
                raise Problem(409,"approval","Review the current evidence and approve the exact preview.")
            if missing_timing:
                raise Problem(409,"audio",blocked)
            if proposal.book:
                check_available(db,self.store.calendar,slot)
                db.execute("""insert into appointments(workspace,campaign,id,booking,starts,kind)
                           values (%s,%s,%s,%s,%s,%s)""",(*scope,cmd.id,uuid4(),slot,proof["kind"]))
            version=grant.version+1
            payload=protect(dict(view=view,previous=previous_values,proposed=proposed_values,
                           previous_action=previous["action"],previous_status=previous["status"],
                           reviewer=digest([scope[0],actor])[:16],reason=cmd.reason.strip(),evidence=evidence,
                           interpretations=[fixes[i] for i in proposal.fixes],source=source,
                           preview=fp,book=proposal.book,listened=bool(item)))
            db.execute("""insert into amendments(workspace,campaign,id,version,request,fingerprint,status,payload)
                       values (%s,%s,%s,%s,%s,%s,%s,%s)""",
                       (*scope,cmd.id,version,key,approval,view["status"],payload))
            self.store.event(db,scope,cmd.id,f"Review amended · Version {version}")
            self.booking.scope(session)
            self.owner(session,scope,data,actor)
            if db.execute("select clock_timestamp() >= %s as expired",(grant.expires,)).fetchone()["expired"]:
                raise Problem(409,"stale","Approval expired. Start a fresh review.")
            return version

    def install(self,router):
        async def run(request,body,audio=False):
            async with self.studio.lock:
                try:
                    session=request.state.session
                    result=await asyncio.to_thread(self.handle,session,body,audio=audio)
                    if isinstance(body,Approval):
                        record=await asyncio.to_thread(self.status,session,body.id)
                        if (not any(r["version"]==result and r["request"]==body.key for r in record["amendments"])
                                or body.book and (not record["booking"] or
                                    record["starts"].isoformat()!=record["proof"]["slot"] or
                                    record["kind"]!=record["proof"]["kind"])):
                            raise Problem(409,"unverified","Check amendment history before retrying.")
                        return record
                    return result
                except (VoiceError,OSError,wave.Error,EOFError):
                    raise Problem(409,"audio","Original recording or consent unavailable.") from None

        @router.post("/amend/open")
        async def start(request: Request, body: Case):
            return await run(request,body)

        @router.post("/amend/audio")
        async def audio(request: Request, body: Window):
            return await run(request,body,True)

        @router.post("/amend/preview")
        async def preview(request: Request, body: Proposal):
            return await run(request,body)

        @router.post("/amend/approve")
        async def approve(request: Request, body: Approval):
            return await run(request,body)
