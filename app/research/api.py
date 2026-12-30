"""Authenticated session -> scoped read model. Source evidence stays immutable."""
import asyncio
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Request, Response
from pydantic import Field

from ..campaign import Strict
from ..core import Problem
from . import store, review_queue, founder, lead_permit, lead_view, lead_rank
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


def read(ws,campaign,selected=None,brief=False,weights=None):
    with store.tx(ws) as db:
        history=db.execute("""select id,config,created,state,revision from runs where config->>'city'=%s
            and config->>'persona'=%s order by created desc limit 25""",(campaign.city,campaign.persona)).fetchall()
        current=next((r for r in history if not selected or r["id"]==selected),None)
        data=dict(history=history,run=current,rows=[],budget=db.execute("select * from totals").fetchone(),
                  revision=campaign.revision,synthetic=store.DB.endswith("_stage"))
        from . import lead_pilot
        data["controlled"]=lead_pilot.status(db,campaign)
        data["permits"]=lead_permit.permits(db,campaign)
        if data["controlled"] and current and str(current["id"])!=data["controlled"]["id"]:
            current=data["run"]=None
        if current and current["config"].get("engine"):
            return lead_view.view(db,data,current)
        if current:
            run=current["id"]
            if not brief:
                if db.execute("select to_regclass('research.pilot_totals') t").fetchone()["t"]:
                    data["pilot"]=db.execute("select * from pilot_totals").fetchone()
                if db.execute("select to_regclass('research.validation_totals') t").fetchone()["t"]:
                    totals=db.execute("select reserved,ceiling,closed,measured from validation_totals where run=%s",(run,)).fetchone()
                    if totals:
                        data["pilot"]=totals
                if db.execute("select to_regclass('research.market_totals') t").fetchone()["t"]:
                    totals=db.execute("select reserved,ceiling,closed,measured from market_totals where run=%s",(run,)).fetchone()
                    if totals:
                        data.update(market=True,pilot=totals)
                if db.execute("select to_regclass('research.focus_totals') t").fetchone()["t"]:
                    totals=db.execute("select reserved,ceiling,closed,measured from focus_totals where run=%s",(run,)).fetchone()
                    if totals:
                        data.update(focus=True,pilot=totals)
                if db.execute("select to_regclass('research.workforce_totals') t").fetchone()["t"]:
                    totals=db.execute("select * from workforce_totals where run=%s",(run,)).fetchone()
                    if totals:
                        data.update(register=totals.pop("assessment"),pilot=totals)
                if db.execute("select to_regclass('research.verification_totals') t").fetchone()["t"]:
                    totals=db.execute("select * from verification_totals where run=%s",(run,)).fetchone()
                    if totals:
                        data.update(register=totals.pop("assessment"),pilot=totals,verification=True)
                data["assessment"]=review_queue.view(db,run)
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
                               parent=profile.get("parent"),domain_basis=profile.get("domain_basis"),ambiguous=bool(profile.get("ambiguous")
                               or profile.get("indicators",{}).get("entity_review")),seen_before=profile.get("previously_seen"))
            data["rows"]=rows
    if current and not brief:
        from .ranking import rank
        from .prospect import operations_for
        rank(data,weights=weights,operations=operations_for(store.PRIVATE,ws,run))
        if data.get("assessment"):
            import hashlib
            ranking=data["ranking"]
            portfolio=founder.load(store.PRIVATE,ws,run,data["assessment"])
            if portfolio:
                data["portfolio"]=portfolio
            token=ranking["revision"]+str(data["assessment"]["edition"])+(portfolio or {}).get("revision","")
            ranking["revision"]=hashlib.sha256(token.encode()).hexdigest()[:20]
        if data.get("register"):
            import hashlib, json
            ranking=data["ranking"]
            ranking["revision"]=hashlib.sha256(json.dumps([ranking["revision"],data["register"]],
                sort_keys=True).encode()).hexdigest()[:20]
    return data


def scoring(value):
    from .ranking import POINTS
    if value is None:
        return None
    parts=value.split(",")
    if len(parts)!=6 or not all(p.isascii() and p.isdigit() and len(p)<=3 for p in parts) or sum(map(int,parts))!=100:
        raise Problem(422,"weights","Enter six whole-number weights totalling 100.")
    return dict(zip(POINTS,map(int,parts)))


@research.get("/{run}/export/{kind}")
async def download(request:Request,run:UUID,kind:Literal["all","eligible","ready","top","dictionary","inventory","prospects","assessment","founder","handover"],revision:str,ranking:str,weights:str|None=None):
    from .exports import export
    s=request.state.session
    s.verify(revision)
    data=await query(read,s.workspace,s.campaign,run,False,scoring(weights))
    if not data["run"] or data["ranking"]["revision"]!=ranking:
        raise Problem(409,"stale","Refresh the selected run before exporting.")
    if data.get("engine"):
        raise Problem(409,"workflow","Use the selected run's lead exports.")
    if kind in ("founder","handover"):
        if not data.get("portfolio"):
            raise Problem(409,"edition","Refresh the reviewed shortlist before exporting.")
        fn = founder.csv_bytes if kind=="founder" else founder.json_bytes
        content=await query(fn,data["portfolio"]["rows"])
    elif kind=="assessment":
        from .assessment import export as export_assessment
        if not data.get("assessment") or not data["assessment"]["edition"]:
            raise Problem(409,"edition","Load retained evidence first.")
        content=await query(export_assessment,data["assessment"]["records"])
    elif kind=="prospects":
        from .register import export as register_csv
        if not data.get("register"):
            raise Problem(409,"register","Select the supervised comparison.")
        content=await query(register_csv,data["register"])
    elif kind=="inventory":
        from .inventory import export as inventory_csv
        if not data.get("market"):
            raise Problem(409,"market","Select a discovery inventory.")
        content=await query(inventory_csv,data["screening"])
    else:
        content=await query(export,data,kind)
    s.verify(revision)
    extension="json" if kind=="handover" else "csv"
    return Response(content,media_type="application/json" if kind=="handover" else "text/csv",headers={"Cache-Control":"private, no-store",
        "Content-Disposition":f'attachment; filename="research-{run}-{kind}.{extension}"'})


@research.get("")
async def list_runs(request:Request, run:UUID|None=None,brief:bool=False,weights:str|None=None):
    session=request.state.session
    campaign=session.campaign
    data=await query(read,session.workspace,campaign,run,brief,scoring(weights))
    if session.campaign.revision!=campaign.revision:
        return {"revision":campaign.revision,"rows":[],"run":None,"history":[]}
    return data


class EngineLaunch(lead_permit.Config):
    revision: str
    request: str


class Handoff(Strict):
    revision: str
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")


@research.post("/engine")
async def start_engine(request:Request, body:EngineLaunch):
    s=request.state.session
    s.verify(body.revision)
    campaign=s.campaign
    if (campaign.city,campaign.persona)!=(body.city,body.persona):
        raise Problem(409,"campaign","Select the current city and buyer first.")
    cfg=lead_permit.Config.model_validate(body.model_dump(exclude={"revision","request"}))
    run=await query(lambda:lead_permit.launch(s.workspace,campaign,cfg,UUID(body.request)))
    s.verify(body.revision)
    return {"id":run}


@research.post("/{run}/handoff")
async def handoff(request:Request,run:UUID,body:Handoff):
    s=request.state.session
    s.verify(body.revision)
    result=await query(lead_view.review,s.workspace,s.campaign,run,body.digest)
    s.verify(body.revision)
    return result


@research.get("/{run}/leads/{kind}")
async def leads(request:Request,run:UUID,kind:Literal["inventory","ranked","complete"],
                revision:str,digest:str,q:str="",facet:Literal["all","buyer","signal","missing",
                "workforce","icp","incumbent","review","complete","local","negative","functional","top"]="all"):
    s=request.state.session
    s.verify(revision)
    data=await query(read,s.workspace,s.campaign,run)
    if not data.get("engine") or data["ranking"]["revision"]!=digest or len(q)>120:
        raise Problem(409,"changed","Refresh this run before exporting.")
    portfolio=data["engine"].get("portfolio")
    if not portfolio and facet in ("negative","functional","top"):
        raise Problem(409,"changed","This filter requires a reviewed workplace portfolio.")
    records=lead_rank.select(data["engine"]["rows"],kind,q,facet)
    from . import commercial
    content=await query(commercial.export if portfolio else lead_rank.export,records)
    s.verify(revision)
    return Response(content,media_type="text/csv",headers={"Cache-Control":"private, no-store",
        "Content-Disposition":f'attachment; filename="leads-{run}-{kind}.csv"'})


@research.post("")
async def start(request:Request, body:Launch):
    s=request.state.session
    s.verify(body.revision)
    if (s.campaign.city,s.campaign.persona)!=(body.city,body.persona):
        raise Problem(409,"stale","Select the current campaign first.")
    if body.commercial:
        raise Problem(403,"closed","Choose a bound research order before starting.")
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


@research.post("/{run}/assessment")
async def decide(request:Request,run:UUID,body:review_queue.Decision):
    s=request.state.session
    s.verify(body.revision)
    await query(checked,s.workspace,s.campaign,run)
    return {"edition":await query(review_queue.apply,s.workspace,run,body)}


@research.post("/{run}/review")
async def review(request:Request,run:UUID,body:Review):
    s=request.state.session
    s.verify(body.revision)
    await query(checked,s.workspace,s.campaign,run)
    await query(save,s.workspace,run,body)
    return {"ok":True}
