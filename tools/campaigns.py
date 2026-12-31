"""Private cross-module campaign decisions. Never edits the source publication."""
from copy import deepcopy
from datetime import date
import json
import os
from threading import RLock
from uuid import uuid4

from fastapi import Request
from pydantic import ValidationError

from app.campaign import Change, PERSONAS
from app.core import Problem, ROOT
from app.outreach import bilingual, generate, portfolio
from app.voice.archive import dpapi, write_private
from tools import targeting as t, municipalities, city_records
from tools.targeting import key, require, stamp
from tools.order95 import POLICY


def draft_step(op, body, p, lead, fields, versions, binding, actor):
    require(lead["status"] not in ("Blocked","Suppressed"),"Resolve the restriction first.")
    role=p["persona"]
    row=dict(company=lead["company"],city=p["city"],mode=portfolio.REVIEW if lead["ready"] else portfolio.HOLD,
             recipient=lead["buyer"] if lead["ready"] else None,
             verified_night_gap=bool(lead["ready"] and fields.get("pattern",{}).get("value")=="Night shift"
                                     and lead["meal"]=="Uncovered shifts" and fields.get("hours")),
             site_refs=[fields[k]["ref"] for k in ("website","address")],
             context=dict(kind="site",refs=[v["ref"] for v in fields.values() if v.get("ref") and not v.get("conflict")]))
    n=len(versions)+1
    old=versions[-1] if versions else {}
    status="Draft" if lead["ready"] else "Discovery draft"
    if op=="prepare":
        picks=[sum(v["action"]=="prepare" for v in versions)%2]*6
        messages=[bilingual.create(row,role,i,picks,n,None,step=step,channel="Email" if i<3 else "LinkedIn",
                    evidence=generate.references(row)) for i,step in enumerate(generate.STEPS)]
    else:
        require(old.get("binding")==binding and body["version"]==old["version"],"Campaign changed. Prepare a new version.")
        messages=deepcopy(old["messages"])
        if op=="edit":
            i=body["index"]
            require(type(i)==int and 0<=i<6)
            for lang in ("de","en"):
                value=body[lang].strip()
                require(0<len(value)<=2000)
                messages[i]["body_"+lang]=value
            bilingual.finish(row,role,i,messages[i])
        elif op in ("review","approve"):
            require(len(messages)==6 and lead["ready"],"Approval is waiting for additional research.")
            status="Ready for review"
            if op=="approve":
                require(old["status"]==status and body["confirm"] is True and old["digest"]==key(messages),
                        "Review all six current messages first.")
                status="Approved"
        else:require(False)
    issues=generate.quality(row,role,messages)
    if any(issues):
        require(op not in ("review","approve"),"Resolve content checks before review or approval.")
        status="Needs review"
    versions.append(dict(version=n,at=stamp(),operator=actor,action=op,binding=binding,profile=p,
                         messages=messages,digest=key(messages),issues=issues,status=status,recipient=row["recipient"],
                         site=lead["address"],evidence=generate.references(row),rules=portfolio.RULES))


def rank(rows,p,db,scope):
    results=[]
    for row in rows:
        ident=str(row["id"])
        data=db["records"].get(key([scope,ident]),{})
        events=data.get("events",[])
        item=t.evaluate(row,p,events)
        binding=key([scope,row.get("observation_digest",row.get("publication_digest")),ident,p,db.get("profileEpoch",db["epoch"]),events,item["holds"],item["buyer"],item["score"],portfolio.RULES])
        versions=data.get("versions",[])
        status="Not generated"
        if versions:
            status=versions[-1]["status"] if binding==versions[-1]["binding"] else "Needs review · stale"
        item.update(binding=binding,draft=status,discoverable=status=="Discovery draft" or item["status"]=="Research required")
        item.update(researchRun=row.get("run952"),local=item["available"])
        results.append(item)
    results.sort(key=lambda i:(i["oldRank"] is None and not i["researchRun"],-i["score"],-i["coverage"],i["oldRank"] or 999,i["company"]))
    for n,item in enumerate(results,1):
        item["rank"]=n
        prev=db["before"].get(key([scope,item["id"]]))
        item["previous"]=prev or dict(score=item["original"],rank=item["oldRank"],weights=t.WEIGHTS)
    return results


def remember(db,scope,rows,p):
    db["before"]={key([scope,r["id"]]):dict(score=r["score"],rank=r["rank"],weights=p["weights"],raw=r["raw"]) for r in rows}


def metrics(rows):
    matches=[r for r in rows if r["bucket"]=="Match"]
    return dict(total=len(rows),local=sum(r["available"] for r in rows),
                identified=sum(bool(r["available"] and r["buyer"]) for r in rows),matching=len(matches),research=sum(r["bucket"]=="Research" for r in rows),
                excluded=sum(r["bucket"]=="Excluded" for r in rows),buyers=sum(bool(r["buyer"]) for r in matches),
                gaps=sum(bool(r["gaps"]) for r in rows),ready=sum(r["ready"] for r in rows),
                approved=sum(r["draft"]=="Approved" for r in rows),qualified=sum(r["qualified"] for r in rows))


def saved_sequence(session,p,row):
    if p["practice"] or p["persona"]!=PERSONAS[0] or not row.get("publication_digest"):
        return None
    from app.outreach import studio
    try:
        source=portfolio.load(session)
        if source.get("engine_revision")!=row["publication_digest"]:return None
        entry=next((v for v in studio.read(source,session)["records"] if str(v["id"])==str(row["id"])),None)
        if entry:
            return dict(status="Held" if entry["research_hold"] else entry["status"],count=len(entry["messages"]),
                        revision=source["engine_revision"])
    except Problem:
        return None


def current_order(db):
    last=db["orders"][-1] if db["orders"] else None
    if (last and last.get("policy")==POLICY and last["epoch"]==db["epoch"] and last["profile"]==db["active"]
            and not last.get("invalidated")):
        return last


class Campaigns:
    def __init__(self):
        self.lock=RLock()
        self.cache={}
        self.test=uuid4().hex if os.getenv("GROWTH_ISOLATED_TEST") else ""

    def source(self,ws,db,p):
        city=p["city"]
        if p["practice"]:
            return list(t.practice_rows(city))+db["samples"].get(city,[]),key([ws,city,"simulation-v1"])
        k=(ws,city,str(date.today()))
        if k not in self.cache:self.cache[k]=t.publication(ws,city)
        rows,digest=self.cache[k]
        return city_records.inventory(rows,db,ws,city),key([ws,city,digest])

    def path(self,ws):
        folder=ROOT.parent/"private"/"rehearsal"
        path=folder/("campaign-"+key([ws,self.test])+".dpapi")
        require(path.resolve()==path)
        return path

    def read(self,ws):
        path=self.path(ws)
        if path.exists():
            db=json.loads(dpapi(path.read_bytes()))
            require(db["workspace"]==ws)
            for p in [db["active"]]+[v["profile"] for v in db["profiles"].values()]:
                p.setdefault("roleMatch",False)
            return db
        return dict(workspace=ws,version=0,epoch=0,active=t.defaults(),profiles={},name="",records={},before={},samples={},orders=[])

    def save(self,db):
        db["version"]+=1
        write_private(self.path(db["workspace"]),json.dumps(db,default=str).encode())

    def progress(self,order):
        from tools.discovery951 import binding, inspect_order
        status=inspect_order(order,self.test)
        ident,message=getattr(self,"checking",(None,None))
        if ident==binding(order) and status["state"]=="Approval required" and "binding" not in status:
            return dict(state="Failed",reason=message) if message else dict(state="Preparing")
        return status

    def idle(self,db):
        order=current_order(db)
        if order:
            require(self.progress(order)["state"] not in ("Preparing","Awaiting authorization","Ready","Starting","Running","Stopping"),
                    "Stop or finish live research before changing the market or order.")

    @staticmethod
    def activate(db,new,name="",restore=False):
        old=db["active"]
        slots=db.setdefault("campaigns",{})
        def slot(p):return ("practice:" if p["practice"] else "market:")+p["city"]
        slots[slot(old)]=dict(profile=old,name=db["name"],generation=db.get("profileEpoch",db["epoch"]))
        previous=slots.get(slot(new))
        if restore and previous:
            new=previous["profile"]
            name=previous["name"]
        if old!=new:
            db["epoch"]+=1
            db["profileEpoch"]=previous["generation"] if previous and previous["profile"]==new else db["epoch"]
        db.update(active=new,name=name)
        slots[slot(new)]=dict(profile=new,name=name,generation=db.get("profileEpoch",db["epoch"]))
        return new

    @staticmethod
    def open_city(db,value):
        try:return municipalities.resolve(value)["city"]
        except Problem as error:
            saved={s["profile"]["city"] for s in db.get("campaigns",{}).values() if not s["profile"]["practice"]}
            if error.status==503 and value in saved|{"Nuremberg","Leipzig"}:return value
            raise

    def switch(self,session,body):
        with self.lock:
            session.verify(body.revision)
            db=self.read(session.workspace)
            p=db["active"]
            city=self.open_city(db,body.city) if body.city!=p["city"] else body.city
            if (p["city"],p["persona"])!=(city,body.persona):
                self.idle(db)
                moved=city!=p["city"]
                new=t.defaults(city,body.persona) if moved else dict(p,persona=body.persona)
                p=self.activate(db,new,restore=moved)
                db["before"]={}
                self.save(db)
            return session.update(Change(city=p["city"],persona=p["persona"],revision=body.revision))

    def handle(self,session,cmd):
        with self.lock:
            ws=session.workspace
            db=self.read(ws)
            p=db["active"]
            actor="Local operator "+key(ws)[:10]
            op=cmd.get("action","view")
            session.verify(session.campaign.revision)
            if op!="view":
                require(cmd["revision"]==session.campaign.revision and cmd["serial"]==db["version"],
                        "Saved state changed. Reload this module.")
            if op in ("approve","review","verify"):
                self.cache.pop((ws,p["city"],str(date.today())),None)
            rows,scope=self.source(ws,db,p)
            items=rank(rows,p,db,scope)
            detail=None
            if op in ("apply","load","reset","practice","import","city","leave"):
                if op=="apply" and cmd["profile"]["city"]!=p["city"]:
                    cmd["profile"]["city"]=self.open_city(db,cmd["profile"]["city"])
                self.idle(db)
                new=(t.defaults(self.open_city(db,cmd["city"]),p["persona"]) if op=="city" else
                     t.defaults(p["city"]) if op=="leave" else t.profile(cmd["profile"]) if op=="apply" else db["profiles"][cmd["name"]]["profile"] if op=="load"
                     else t.defaults(p["city"],PERSONAS[1],True) if op=="practice" else
                     t.defaults(session.campaign.city,session.campaign.persona,True) if op=="import" else t.defaults())
                if op=="import":
                    order=session.simulation
                    require(order.valid() and order.phase in ("Completed","Limit reached","Cancelled") and order.projections)
                    saved=db["samples"].setdefault(new["city"],[])
                    for row in order.projections:
                        if not any(r["id"]==row["id"] for r in saved):
                            saved.append(dict(row,practice=True))
                remember(db,scope,items,p)
                if op=="apply":require(new["practice"]==p["practice"])
                p=self.activate(db,new,cmd["name"] if op=="load" else "",restore=op in ("city","leave"))
            elif op in ("save","duplicate","rename"):
                name=t.clean(cmd["name"],2,72)
                profiles=db["profiles"]
                require(name not in profiles or op=="save" and name==db["name"],"Choose a distinct profile name.")
                old=cmd.get("old")
                source=p if op=="save" else profiles[old]["profile"]
                if op=="rename":del profiles[old]
                if op=="save" or op=="rename" and db["name"]==old:db["name"]=name
                profiles[name]=dict(profile=source,updated=stamp())
            elif op in ("operator","authorize","cancel","invalidate"):
                from tools.discovery951 import inspect_order
                order=current_order(db)
                require(order and order["id"]==cmd["order"] and not p["practice"],"Review a new research order.")
                status=inspect_order(order,self.test)
                if op=="operator":
                    from tools.research_review import begin
                    require(self.progress(order)["state"]=="Approval required" and not order.get("authorize")
                            and order["purpose"]=="Discovery","Review a fresh discovery order first.")
                    begin(self,order)
                elif op=="authorize":
                    require(not order.get("authorize") and not self.test and status["state"]=="Ready"
                            and status["token"]==cmd.get("confirmation") and cmd.get("confirm") is True,
                            "Approval expired or unavailable. Refresh progress before starting a new review.")
                    order["authorize"]=dict(operator=actor,at=stamp(),seal=status["token"])
                elif op=="cancel":
                    require(status["state"] in ("Ready","Starting","Running") and not order.get("cancel"))
                    order["cancel"]=dict(operator=actor,at=stamp())
                else:
                    self.idle(db)
                    order["invalidated"]=stamp()
            elif op=="workplace":
                self.idle(db)
                require(not p["practice"],"Choose a saved campaign.")
                candidates=city_records.queue(db,ws,p["city"],rows)
                entry=next((r for r in candidates if r["id"]==cmd["candidate"]),None)
                require(entry and entry["binding"]==cmd.get("binding"),"Evidence changed. Reload the research queue.")
                city_records.verify_candidate(db,ws,entry,cmd["evidence"],actor)
            elif op=="plan":
                from tools.order95 import plan
                self.idle(db)
                require(not p["practice"])
                cmd["profile"]["city"]=municipalities.resolve(cmd["profile"]["city"])["city"]
                new=t.profile(cmd["profile"])
                if new!=p:
                    remember(db,scope,items,p)
                    p=self.activate(db,new)
                    rows,scope=self.source(ws,db,p)
                db["orders"].append(dict(plan(ws,p,cmd,len(rows),actor),epoch=db["epoch"]))
            elif op!="view":
                ident=cmd["id"]
                row=next(r for r in rows if str(r["id"])==ident)
                item=next(i for i in items if i["id"]==ident)
                if op!="detail":
                    require(item["binding"]==cmd.get("binding"),"Evidence changed. Reopen this workplace before continuing.")
                record=db["records"].setdefault(key([scope,ident]),dict(events=[],versions=[]))
                fields=t.effective(row,record["events"])
                if op=="detail":
                    detail=dict(**record,observations=row.get("observations952",[]),saved=saved_sequence(session,p,row),fields=fields,baseline=row["fields"],trace=row.get("trace"),asof=row["as_of"],
                                decision=row.get("decision"),risk=row.get("risk"))
                elif op=="verify":
                    evidence=t.verify(cmd["evidence"],p,actor,fields)
                    remember(db,scope,items,p)
                    after=t.evaluate(row,p,record["events"]+[evidence])
                    def audit(r):
                        return {k:r[k] for k in ("score","status","holds","coverage","qualified")}
                    evidence.update(company=item["company"],site=item["address"],old=fields.get(evidence["field"],{}).get("value","Unknown"),
                        before=audit(item),after=audit(after),resolved=sorted(set(item["holds"])-set(after["holds"])),
                        added=sorted(set(after["holds"])-set(item["holds"])),scope_id=scope,city=p["city"],employer=ident)
                    record["events"].append(evidence)
                else:
                    draft_step(op,cmd,p,item,fields,record["versions"],item["binding"],actor)
            if op not in ("view","detail","operator"):
                rows,scope=self.source(ws,db,p)
                items=rank(rows,p,db,scope)
                self.save(db)
                if op in ("apply","reset","load","practice","import","city","leave") or (op=="plan" and (session.campaign.city,session.campaign.persona)!=(p["city"],p["persona"])):
                    session.update(Change(city=p["city"],persona=p["persona"],revision=session.campaign.revision))
            from tools.discovery951 import inspect_order
            order=current_order(db)
            status=self.progress(order) if order else None
            saved=sorted({v["profile"]["city"] for v in db.get("campaigns",{}).values() if not v["profile"]["practice"]}|{"Nuremberg","Leipzig"})
            pending=[] if p["practice"] else city_records.queue(db,ws,p["city"],rows)
            counts=metrics(items)
            counts.update(discovered=counts["total"]+len(pending),unresolved=len(pending))
            return dict(queue=pending,campaignId=key([ws,p["city"],p["practice"]])[:12],markets=saved,serial=db["version"],revision=session.campaign.revision,profile=p,name=db["name"],profiles=db["profiles"],
                        rows=items,detail=detail,metrics=counts,operator=actor,original=t.defaults(),personas=PERSONAS,
                        sectors=list(t.SECTORS),categories=t.CATEGORIES,signals=t.SIGNALS,sources=t.SOURCES,options=t.OPTIONS,
                        mockResearch=bool(os.getenv("GROWTH_ISOLATED_TEST")),towns=list(t.area_market.market("Nuremberg",25)),order=order,live=status)


def attach(app,access):
    campaigns=access.campaigns=Campaigns()

    @app.get("/api/v1/targets/city")
    def city(request:Request,q:str="",search:bool=False):
        session=request.state.session
        session.verify(session.campaign.revision)
        require(0<len(q)<=160)
        if search:
            try:return municipalities.search(q)
            except OSError:raise Problem(503,"directory","Restore the local municipality register and retry.") from None
        place=municipalities.resolve(q)
        with campaigns.lock:
            ws=session.workspace
            return dict(**place,count=len(campaigns.source(ws,campaigns.read(ws),t.defaults(place["city"]))[0]))

    @app.get("/api/v1/targets/markets")
    def markets(request:Request):
        session=request.state.session
        session.verify(session.campaign.revision)
        with campaigns.lock:
            db=campaigns.read(session.workspace)
            choices={m["profile"]["city"] for m in db.get("campaigns",{}).values()}|{"Nuremberg","Leipzig","Hamburg"}
            return {city:len(campaigns.source(session.workspace,db,t.defaults(city))[0]) for city in choices}

    @app.get("/api/v1/targets/progress")
    def progress(request:Request):
        session=request.state.session
        with campaigns.lock:
            session.verify(session.campaign.revision)
            db=campaigns.read(session.workspace)
            order=current_order(db)
            return dict(order=order["id"] if order else None,serial=db["version"],
                        revision=session.campaign.revision,live=campaigns.progress(order) if order else None)

    @app.get("/api/v1/targets")
    def current(request:Request):
        return campaigns.handle(request.state.session,{})

    @app.post("/api/v1/targets")
    def targets(request:Request,body:dict):
        try:return campaigns.handle(request.state.session,body)
        except (ValueError,TypeError,KeyError,StopIteration,AttributeError,ValidationError):
            raise Problem(409,"target","Check the campaign, selection and verification fields.") from None

