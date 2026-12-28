"""Versioned private evidence decisions. No API payload can supply a source or a value."""
from typing import Literal
from uuid import UUID

from pydantic import Field

from ..campaign import Strict
from ..core import Problem
from . import assessment, store, verification


class Decision(Strict):
    revision: str
    request: UUID = Field(strict=False)
    edition: int = Field(ge=0)
    action: Literal["replay","accept","correct","reject","defer"]
    ref: str = Field(default="",max_length=320)
    choice: str = Field(default="",max_length=320)
    reason: str = Field(min_length=4,max_length=240)


def publish(db,ws,run,cfg):
    """Offer the same edition workflow for completed commercial snapshots."""
    if not db.execute("select to_regclass('research.assessment_inputs') t").fetchone()["t"]:
        return
    if db.execute("select 1 from assessment_inputs where run=%s",(run,)).fetchone():
        return
    from datetime import datetime,timezone
    from . import intelligence, prospect
    entries=[]
    audits={}
    today=datetime.now(timezone.utc).date()
    latest=db.execute("""select distinct on (s.identity) s.identity,s.document,c.profile from snapshots s
        join companies c on c.run=s.run and c.identity=s.identity
        where s.run=%s and s.workspace=%s order by s.identity,s.edition desc""",(run,ws)).fetchall()
    for item in latest:
        doc=item["document"]
        if not doc.get("extraction"):
            continue
        key=item["identity"]
        profile=item["profile"]
        row=dict(document=doc,name=profile["name"],domain=key,domain_basis=profile.get("domain_basis"),
                 ambiguous=profile.get("ambiguous",False))
        p=intelligence.assess(row,cfg,today)
        facts=prospect.facts(p,cfg)
        badge=prospect.evaluate(facts,cfg.prospect_weights)
        buyer=p.get("buyer") or {}
        meal=p["lunch"] if p["lunch_scope"]=="Site" else ""
        canteen="Absent" if "No internal canteen" in meal else "Present" if "Internal canteen" in meal else "Unknown"
        record=assessment.align(dict(id=key,name=p["name"],domain=key,workplace=p["address"].get("value","Unknown"),
            industry=p["industry"] or "Unknown",scale=p["staff"]["original"] or "Unknown",lunch=p["lunch"],
            eligible=p["eligible"],buyer=buyer.get("value"),prospect=badge,facts=facts,
            priority=badge["priority"],reference_day=today.isoformat(),next=badge["question"],
            urls=list(dict.fromkeys(c["url"] for c in doc["claims"] if c.get("url")))),
            estimate=facts["allocated"],canteen=canteen,decision=bool(buyer.get("confirmed")),locality=p["address"].get("city"))
        entries.append(dict(record=record,target=p["name"],saved=True))
        audits[key]=doc["extraction"]
    if entries:
        from uuid import uuid4
        db.execute("insert into assessment_inputs values(%s,%s,%s)",(ws,run,store.Jsonb(entries)))
        db.execute("""insert into assessment_editions(workspace,run,edition,request,action,result)
            values(%s,%s,1,%s,%s,%s)""",(ws,run,uuid4(),store.Jsonb(dict(request=dict(action="snapshot",
                reason="Worker extraction"))),store.Jsonb(project(entries,audits,[],cfg))))


def seed(ws,run,inputs):
    if not inputs or len(inputs)>60 or len({i["record"]["id"] for i in inputs})!=len(inputs):
        raise ValueError("Check source batch")
    with store.tx(ws,worker=True) as db:
        if not db.execute("select 1 from runs where id=%s and workspace=%s",(run,ws)).fetchone():
            raise ValueError("Incorrect run")
        db.execute("""insert into assessment_inputs(workspace,run,inputs) values(%s,%s,%s)
                      on conflict(run) do nothing""",(ws,run,store.Jsonb(inputs)))
        if db.execute("select inputs from assessment_inputs where run=%s",(run,)).fetchone()["inputs"]!=inputs:
            raise ValueError("Source batch changed")


def load(db,run):
    return db.execute("""select edition,created,result from assessment_editions
                       where run=%s order by edition desc limit 1""",(run,)).fetchone()


def view(db,run):
    if not db.execute("select to_regclass('research.assessment_inputs') t").fetchone()["t"]:
        return None
    if not db.execute("select 1 from assessment_inputs where run=%s",(run,)).fetchone():
        return None
    current=load(db,run)
    if not current:
        return dict(edition=0,queue=[],records=[],history=[])
    payload=current["result"]
    log=db.execute("""select edition,created,action from assessment_editions
                      where run=%s order by edition""",(run,)).fetchall()
    return dict(edition=current["edition"],records=payload["records"],queue=payload["queue"],
                history=log,blocks=sum(len(a["blocks"]) for a in payload["audits"].values()))


def options(inputs,audits):
    result={}
    for entry in inputs:
        r=entry["record"]
        key=r["id"]
        for c in audits[key]["decisions"]:
            if c["outcome"]=="REJECTED":
                continue
            # A factual correction must select a second independently supported candidate.
            confirmable=(c["field"] in ("buyer","address","frequency","company_staff")
                         and (c["outcome"]=="ACCEPTED" or c["reason"] in
                              ("Check branch assignment","Confirm employer at this address",
                               "Separate workplaces or competing observations")))
            if c["reason"]=="Confirm legal operator" and c["field"]=="buyer" and r["prospect"]["stages"]["verified_local"]:
                confirmable=any(t["url"]==c["url"] and c["person"] in t["wording"] and
                                c["role"] in t["wording"] for t in r.get("supporting",[]))
            ref=key+"."+c["ref"]
            result[ref]=dict(c,key=key,company=r["name"],id=ref,can_accept=confirmable,
                             confidence="Supported" if c["outcome"]=="ACCEPTED" else "Review needed")
    return result


def project(inputs,audits,events,cfg):
    items=options(inputs,audits)
    resolved={e["ref"] for e in events if e["action"]!="defer"}
    resolved.update(e["choice"] for e in events if e["action"]=="correct")
    deferred={e["ref"] for e in events if e["action"]=="defer"}
    records=[]
    for entry in inputs:
        seed=entry["record"]
        key=seed["id"]
        active=[dict(e,choice=e["choice"].rsplit(".",1)[1]) for e in events
                if e["ref"].rsplit(".",1)[0]==key and e["action"] in ("accept","correct")]
        records.append(assessment.project(seed,audits[key],active,cfg))
    queue=[]
    for ref,item in items.items():
        if ref in resolved or item["outcome"]!="REVIEW REQUIRED":
            continue
        peers=[x for x in items.values() if x["key"]==item["key"] and x["field"]==item["field"]
               and x["value"]!=item["value"]]
        if any(other["key"]==item["key"] and other["field"]==item["field"] and
               other["value"]==item["value"] and other["url"]==item["url"] for other in queue):
            continue
        queue.append(dict(item,deferred=ref in deferred,alternatives=[
            dict(id=x["id"],value=x["value"],quote=x["quote"],url=x["url"]) for x in peers if x["can_accept"]
            and x["id"] not in resolved],conflicts=list(dict.fromkeys(x["value"] for x in peers))))
    queue.sort(key=lambda c:(c["deferred"],not c["can_accept"],c["field"]!="buyer",c["company"]))
    records.sort(key=lambda r:(not r["assessment_ready"],-r["prospect"]["score"],r["name"]))
    return dict(audits=audits,records=records,queue=queue,events=events)


def apply(ws,run,body):
    request=body.model_dump(mode="json",exclude={"revision","request"})
    if len(body.reason.strip())<4:
        raise Problem(422,"reason","Explain this decision.")
    with store.tx(ws) as db:
        source=db.execute("""select i.inputs,r.config from assessment_inputs i join runs r on r.id=i.run
                              where i.run=%s and i.workspace=%s""",(run,ws)).fetchone()
        if not source:
            raise Problem(404,"source","No retained batch in this workspace.")
        db.execute("select pg_advisory_xact_lock(hashtext(%s))",("assessment-"+str(run),))
        old=db.execute("select run,action,edition from assessment_editions where request=%s",(body.request,)).fetchone()
        if old:
            if old["run"]==run and old["action"]["request"]==request:
                return old["edition"]
            raise Problem(409,"replay","This request already has a different decision.")
        last=load(db,run)
        if body.edition!=(last["edition"] if last else 0):
            raise Problem(409,"stale","Review changed. Refresh first.")
        cfg=store.Settings.model_validate(source["config"])
        inputs=source["inputs"]
        events=list(last["result"]["events"]) if last else []
        action=dict(request=request)
        if body.action=="replay":
            audits={}
            for item in inputs:
                if item.get("saved"):
                    key=item["record"]["id"]
                    audits[key]=last["result"]["audits"][key]
                    continue
                result=verification.replay(item["target"],item["pages"],cfg,limit=8)
                audits[item["record"]["id"]]=result["document"]["extraction"]
            if last and audits!=last["result"]["audits"] and events:
                raise Problem(409,"changed","Extractor changed. Preserve this edition and review a new batch.")
        else:
            if not last:
                raise Problem(409,"replay","Load retained evidence first.")
            audits=last["result"]["audits"]
            item=next((x for x in last["result"]["queue"] if x["id"]==body.ref),None)
            if not item:
                raise Problem(409,"stale","This item is no longer pending.")
            if body.action=="accept" and not item["can_accept"]:
                raise Problem(422,"unsupported","An independent source check is required.")
            if body.action=="correct" and not any(x["id"]==body.choice for x in item["alternatives"]):
                raise Problem(422,"unsupported","Choose an evidenced correction.")
            choice=body.choice if body.action=="correct" else body.ref
            selected=options(inputs,audits)[choice]
            action.update(source=item["source_id"],selected=selected["source_id"],block=selected["block_id"],
                          company=item["company"],field=item["field"],value=selected["value"])
            events.append(dict(action=body.action,ref=body.ref,choice=choice))
        result=project(inputs,audits,events,cfg)
        db.execute("""insert into assessment_editions(workspace,run,edition,request,action,result)
                      values(%s,%s,%s,%s,%s,%s)""",(ws,run,body.edition+1,body.request,store.Jsonb(action),store.Jsonb(result)))
        return body.edition+1
