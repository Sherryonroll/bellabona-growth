"""Authenticated session -> scoped read model. Source evidence stays immutable."""
import asyncio
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Request
from pydantic import Field

from ..campaign import Strict
from ..core import Problem
from . import store
from .evidence import REQUIRED

research=APIRouter(prefix="/api/v1/research")
slots=asyncio.Semaphore(4)


class Launch(store.Settings):
    revision: str
    request: str


class Control(Strict):
    action: Literal["pause","resume","cancel"]
    revision: str


class Review(Strict):
    revision: str
    request: str
    snapshot: int
    ref: str = Field(pattern=r"^[a-f0-9]{16}$")
    decision: Literal["confirm","reject","flag"]
    note: str = Field(min_length=4,max_length=300)


async def query(fn,*args):
    try:
        async with asyncio.timeout(7), slots:
            return await asyncio.to_thread(fn,*args)
    except (OSError,psycopg.Error):
        raise Problem(503,"offline","Research storage unavailable. Check the local database and retry.") from None
    except ValueError:
        raise Problem(422,"invalid","Check the request identifier.") from None


def summary(profile,doc,reviews,cfg):
    facts={}
    for c in doc["claims"]:
        decision=next((r["decision"] for r in reversed(reviews) if r["field"]==c["ref"]),None)
        if decision:
            c["decision"]=decision
        if c["field"]=="warning" or decision in ("reject","flag"):
            continue
        if decision=="confirm" or (not decision and c["status"]=="supported"):
            facts.setdefault(c["field"],[]).append(c)
    people={}
    for c in sorted(facts.pop("buyer",[]),key=lambda c:(not c.get("relevant"),not c.get("direct"),c.get("scope")!="local")):
        people.setdefault(c.get("person",c["value"]).casefold(),c)
    if people:
        facts["professional"]=list(people.values())
        for person in people.values():
            if person.get("relevant"):
                facts.setdefault("buyer",[]).append(person)
            if person.get("authority")=="Documented":
                facts.setdefault("authority",[]).append(person)
    for field in ("local","address","legal","lunch","employer_lunch"):
        if len(facts.get(field,[]))>1:
            del facts[field]
    missing=[field for field in REQUIRED if not facts.get(field)]
    flags=sorted({c["field"] for c in doc["claims"] if c["status"]!="supported"
                  and c.get("decision") not in ("confirm","reject")})
    hints={}
    for c in doc["claims"]:
        if c.get("decision")=="reject" or c["field"] in facts:
            continue
        if c["field"]=="buyer" and c["source"]=="extract" and not people:
            hints["buyer"]="Role to verify"
        elif c["field"]=="industry" and c["source"]=="extract":
            hints.setdefault("industry",c["value"]+" · check")
        elif c["field"] in ("lunch","move","hiring"):
            hints[c["field"]]="Check "+c["field"]
    local=facts.get("local",[{}])[0]
    threshold=(local.get("lower") or 0)>=cfg["minimum"]
    fit=threshold and "address" in facts
    def describe(c):
        return c["value"] if c.get("field")!="local" else c["value"]+" · "+c.get("kind",c.get("scope","check scope"))
    actions={"legal":"Match the legal entity to an imprint.","address":"Find a street and postal code in this city.",
             "local":"Find a local staff figure with a clear scope.","industry":"Verify the employer’s own business activity.",
             "buyer":"Verify a relevant current role.","lunch":"Check meal provision at this site."}
    blockers=[actions[k] for k in missing]
    if not threshold and local:
        blockers.append(f"No supported minimum of {cfg['minimum']} local staff.")
    if facts.get("lunch") and any(c["value"]=="Internal canteen" for c in facts["lunch"]):
        blockers.append("Existing canteen. Check for an uncovered need.")
    verified=fit and local.get("scope")=="site" and "legal" in facts and "attendance" in facts and any(
        c["value"] in ("No internal canteen","Partial coverage") for c in facts.get("lunch",[]))
    eligible=fit and all(facts.get(k) for k in ("industry","legal")) and any(
        c["value"] in ("No internal canteen","Partial coverage") for c in facts.get("lunch",[]))
    return dict(discovered=True,research_attempted=bool(doc.get("pages") or doc.get("errors") or doc.get("sources")),
                research_complete=not missing,commercially_eligible=eligible,buyer_identified=bool(facts.get("buyer")),
                priority=profile.get("priority","Not assessed"),priority_reason=profile.get("priority_reason",""),
                field_status={k:"Supported" if k in facts else "Review" if k in flags else "Unknown" for k in REQUIRED},
                confidence=("Direct first-party wording" if local.get("independent") else "Reviewed source" if local else "Unknown"),
                values={k:" / ".join(describe(c) for c in v[:3]) for k,v in facts.items()},
                fit="Verified ICP" if verified else "Potential ICP" if fit else "Unconfirmed",
                threshold=threshold,blockers=blockers,whole_site=local.get("exact_site"),
                estimate=local.get("approximate"),professionals=len(people),workforce_kind=local.get("kind"),scope=local.get("scope"),
                hints=hints,missing=missing,flags=flags,qualified=False,lower=local.get("lower"),upper=local.get("upper"))


def read(ws,campaign,selected=None,brief=False):
    with store.tx(ws) as db:
        history=db.execute("""select id,config,created,state,revision from runs where config->>'city'=%s
            and config->>'persona'=%s order by created desc limit 25""",(campaign.city,campaign.persona)).fetchall()
        current=next((r for r in history if not selected or r["id"]==selected),None)
        data=dict(history=history,run=current,rows=[],budget=db.execute("select * from totals").fetchone(),
                  revision=campaign.revision,synthetic=store.DB.endswith("_stage"))
        if current:
            run=current["id"]
            if not brief:
                data["screening"]=db.execute("select screening from runs where id=%s",(run,)).fetchone()["screening"]
            rows=db.execute("""select c.profile,coalesce(j.state,'discovered') state,j.message,s.id,s.document from companies c
              left join jobs j on j.run=c.run and j.unit=c.identity left join lateral
              (select id,document from snapshots where run=c.run and identity=c.identity
               order by edition desc limit 1) s on true where c.run=%s and j.message is distinct from 'Screened out' order by j.id""",(run,)).fetchall()
            reviews=db.execute("""select snapshot,field,decision,note,created from reviews where run=%s
                order by id""",(run,)).fetchall()
            data["jobs"]=db.execute("select state,message,attempts from jobs where run=%s order by id",(run,)).fetchall()
            for row in rows:
                profile=row.pop("profile")
                doc=row.pop("document") or {"claims":[],"pages":[],"errors":[]}
                notes=[r for r in reviews if r["snapshot"]==row["id"]]
                row.update(name=profile["name"],domain=profile["id"],researched=bool(doc["pages"]),
                           **summary(profile,doc,notes,current["config"]))
                if not brief:
                    row.update(document=doc,reviews=notes,seeds=profile.get("origins",[])+profile["seeds"][:2],
                               domain_basis=profile.get("domain_basis"))
            data["rows"]=rows
        return data


@research.get("")
async def list_runs(request:Request, run:UUID|None=None,brief:bool=False):
    session=request.state.session
    campaign=session.campaign
    data=await query(read,session.workspace,campaign,run,brief)
    if session.campaign.revision!=campaign.revision:
        return {"revision":campaign.revision,"rows":[],"run":None,"history":[]}
    return data


@research.post("")
async def start(request:Request, body:Launch):
    s=request.state.session
    s.verify(body.revision)
    if (s.campaign.city,s.campaign.persona)!=(body.city,body.persona):
        raise Problem(409,"stale","Select the current campaign first.")
    cfg=store.Settings(**body.model_dump(exclude={"revision","request"}))
    campaign=s.campaign
    run=await query(lambda:store.start(s.workspace,campaign.run,body.revision,cfg,UUID(body.request)))
    return {"id":run}


def checked(ws,campaign,run):
    with store.tx(ws) as db:
        found=db.execute("""select 1 from runs where id=%s and config->>'city'=%s
                            and config->>'persona'=%s""",(run,campaign.city,campaign.persona)).fetchone()
        if not found:
            raise Problem(404,"run","Run not available in this campaign.")


@research.post("/{run}/control")
async def control(request:Request,run:UUID,body:Control):
    s=request.state.session
    s.verify(body.revision)
    await query(checked,s.workspace,s.campaign,run)
    await query(store.control,s.workspace,run,body.action)
    return {"ok":True}


def save(ws,run,body):
    with store.tx(ws) as db:
        row=db.execute("""select document from snapshots s where run=%s and id=%s and not exists
            (select from snapshots t where s.run=t.run and s.identity=t.identity and t.edition>s.edition)""",
            (run,body.snapshot)).fetchone()
        claim=next((c for c in row["document"]["claims"] if c["ref"]==body.ref),None) if row else None
        if not claim or claim["field"]=="warning" or (body.decision=="confirm" and claim["source"]!="extract"):
            raise Problem(422,"source","Confirm only an extracted, inspectable claim.")
        if not body.note.strip() or len(body.note.strip())<4:
            raise Problem(422,"note","Explain the evidence decision.")
        changed=db.execute("""insert into reviews(workspace,run,snapshot,field,decision,note,request)
          values(%s,%s,%s,%s,%s,%s,%s) on conflict(workspace,request) do nothing""",
          (ws,run,body.snapshot,body.ref,body.decision,body.note,UUID(body.request)))
        if not changed.rowcount and not db.execute("""select 1 from reviews where request=%s
            and run=%s and snapshot=%s and field=%s and decision=%s and note=%s""",
            (UUID(body.request),run,body.snapshot,body.ref,body.decision,body.note)).fetchone():
            raise Problem(409,"replay","Review request changed. Reopen this record.")


@research.post("/{run}/review")
async def review(request:Request,run:UUID,body:Review):
    s=request.state.session
    s.verify(body.revision)
    await query(checked,s.workspace,s.campaign,run)
    await query(save,s.workspace,run,body)
    return {"ok":True}
