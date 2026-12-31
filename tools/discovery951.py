"""Attended discovery with independent desktop approval and an exact browser acknowledgment."""
import json
import httpx
import secrets
import time
import threading
from uuid import UUID
from hashlib import sha256

from app.core import ROOT
from app.gpu import lock
from app.research import area_control, area_market, lead_account, lead_facts, lead_pilot, lead_rank, lead_worker, store
from app.research.provider import Tavily, compact, destination
from app.voice.archive import dpapi, write_private
from tools import employer_discovery as employers, targeting as t
from tools.order95 import POLICY, specification, configuration, terms
from tools.city_records import inventory, workplace

HOME=ROOT.parent/"private"/"rehearsal"
JOURNAL=HOME/"research951.dpapi"
FINAL=("Completed","Failed","Stopped")
INSTANCE=secrets.token_hex(16)


METER_INTERVAL=100


class CandidateFailure(Exception):
    """Only for a single employer with a reconciled provider receipt."""


class Halt(Exception):
    """Only fixed operator messages may be published."""


INVALID="Invalid order or changed inputs. Prepare a new order."
SYNC="Campaign and worker are out of sync. Refresh the campaign and review the current order."
EXPIRED="Approval expired. Prepare a fresh order and complete both approvals within the displayed time."
UNCERTAIN="Possible charge without a receipt. Do not retry. Reconcile the protected journal and provider usage."
LIMIT="No verified prepaid credits remain for this order or API key. Research stopped."
OFFLINE="Worker stopped responding. Check the last reservation and reconcile usage before continuing."
METER="Usage could not be verified. Check connectivity, account counters and the API key limit."
REJECTED="Provider rejected the request. Check account access and reconcile usage before retrying."
STOPPED="Cancelled by the operator. Recorded charges remain reserved."
INTEGRITY="The reviewed source changed. Restore the verified build before continuing."


def guard(condition,reason=INVALID):
    if not condition:raise Halt(reason)


# The unified server polls the same encrypted file the worker replaces.
# Windows can deny the atomic replace while a progress reader holds it open.
_checkpoint_lock=threading.Lock()


def load(path):
    with _checkpoint_lock:
        guard(path.resolve()==path)
        payload=path.read_bytes()
    return json.loads(dpapi(payload))


def save(path,data):
    with _checkpoint_lock:
        guard(path.resolve()==path)
        write_private(path,json.dumps(data,default=str).encode())


def binding(order):
    return t.key({k:v for k,v in order.items() if k not in ("authorize","cancel","invalidated")})


def path(order):
    return HOME/("progress-"+binding(order)+".dpapi")


def inspect_order(order,test=False):
    if order["purpose"]!="Discovery":
        return dict(state="Preparation only",reason="Refresh and missing-field work require a separate reviewed source list.")
    result=dict(state="Approval required",reason="Verify the balance and approve independently on this Windows desktop.")
    if test or not path(order).exists():
        if order.get("authorize"):return dict(state="Failed",reason="Missing worker record. Reconcile before continuing.")
        return result
    try:
        job=load(path(order))
        guard(job["binding"]==binding(order))
        if job["state"] not in FINAL:
            remaining=job["until"]-time.time()
            if job.get("instance",INSTANCE)!=INSTANCE:
                job.update(state="Stopped",reason=UNCERTAIN if job.get("pending") else OFFLINE)
            elif remaining<=0 or not 0<=time.time()-job["seen"]<(181 if job["state"]=="Awaiting authorization" else 45):
                job.update(state="Stopped",reason=EXPIRED if remaining<=0 and not order.get("authorize") else OFFLINE)
                if job.get("pending"):job.update(reason=UNCERTAIN)
            elif order.get("cancel"):job["state"]="Stopping"
            elif order.get("authorize") and job["state"]=="Ready":job["state"]="Starting"
        if job["state"]=="Stopped" and not job.get("reason"):
            job["reason"]=EXPIRED if job["until"]<=job["seen"] else SYNC
        job.pop("instance",None)
        job.pop("evidence",None)
        job.pop("researchRows",None)
        if "discoveryRequests" not in job and job.get("searches") is not None and job.get("reserved") and JOURNAL.exists():
            journal=load(JOURNAL)
            tickets=[r for r in journal["tickets"] if r["order"]==order["id"]]
            if (journal["workspace"]==order["workspace"] and len(tickets)==job["reserved"]
                    and all(t.get("cost") in (0,1) for t in tickets)):
                searches=[r for r in tickets if r["operation"]=="search"]
                extracts=[r for r in tickets if r["operation"]=="extract"]
                job.update(discoveryRequests=job["searches"],targetedRequests=len(searches)-job["searches"],
                           extractRequests=len(extracts),extractCredits=sum(r["cost"] for r in extracts),
                           searchCredits=sum(r["cost"] for r in searches))
                if job.get("reason")==REJECTED and job["state"]=="Stopped":
                    job["reason"]="GET /usage was rejected. Historical HTTP status and response were not retained. All reserved requests have receipts."
        if job["state"]!="Ready":job.pop("token",None)
        return job
    except Exception:
        return dict(state="Failed",reason="Check the protected worker record before continuing.")


def source_pin():
    root=ROOT.parent
    inputs=sorted([*ROOT.glob("research/*.py"),*(root/f for f in (
        "Review-Discovery.ps1","tools/research_review.py","tools/research_prompt.py","tools/discovery951.py","tools/campaigns.py","tools/order95.py","tools/unified.py",
        "tools/targeting.py","tools/employer_discovery.py","tools/municipalities.py","tools/gv100.json","tools/city_records.py","app/gpu.py","app/voice/archive.py","app/voice/vault.py","app/demo_paths.py",
        "app/main.py","app/access.py","app/campaign.py","app/static/js/targets.js"))])
    guard(all(f.resolve()==f for f in inputs))
    return t.key({f.relative_to(root).as_posix():sha256(f.read_bytes()).hexdigest() for f in inputs})


def historical(ws):
    guard(lead_pilot.workspace()==UUID(ws) and not lead_pilot.selected())
    lead_account.history()
    with store.tx(UUID(ws),worker=True) as db:
        db.execute("set transaction read only")
        count=db.execute("""select count(*) n from regional_orders where identity=engine_identity()
                         and workspace=%s and state='closed'""",(UUID(ws),)).fetchone()["n"]
        guard(count==len(area_control.CAPS))
        rows=area_control.totals(db).values()
        guard(len(rows)==len(area_control.CAPS) and all(r["closed"] for r in rows))
        guard(not db.execute("select 1 from engine_grants where provider='tavily' and not closed").fetchone())
        guard(not db.execute("select 1 from jobs where state in ('queued','running','paused')").fetchone())
        return sum(r["held"] for r in rows),sum(r["spent"] for r in rows)


# Last independently reconciled counters before the closed regional work.
# These are usage offsets, never spending limits. They must match the journal.
ACCOUNT_START, KEY_START = 314, 311
BILLING="Prepaid-only billing could not be verified. Check the plan, pay-as-you-go and automatic top-ups."
MISMATCH="Provider counters show unexpected usage or a reset. Reconcile the account and API key before continuing."


def count(value):
    guard(type(value) is int and value>=0,METER)
    return value


def balance(report,prior,ledger):
    held,spent=map(count,prior)
    guard(held==spent,UNCERTAIN)
    tickets=ledger["tickets"]
    guard(all(type(a.get("cost")) is int and a["cost"] in (0,1) for a in tickets),UNCERTAIN)
    measured=sum(a["cost"] for a in tickets)
    account,key=report["account"],report["key"]
    flags=("auto_topup","auto_recharge","paygo_enabled","pay_as_you_go_enabled",
           "auto_recharge_enabled","auto_topup_enabled","auto_top_up","auto_top_up_enabled")
    guard(str(account.get("current_plan")).lower() in ("researcher","free","free tier","researcher (free)")
          and count(account.get("paygo_usage"))==0 and "paygo_limit" in account
          and (account["paygo_limit"] is None or count(account["paygo_limit"])==0)
          and all(account.get(flag,False) is False for flag in flags),BILLING)
    total=count(account.get("plan_limit"))
    used=count(account.get("plan_usage"))
    personal=count(key.get("usage"))
    guard(total>0 and used<=total and "limit" in key,METER)
    key_limit=None if key["limit"] is None else count(key["limit"])
    # Aggregate usage is not a per-request acknowledgment. A durable receipt
    # consumes prepaid headroom even when /usage never posts its cost.
    floor=count(ledger.get("settled",0))
    guard(floor<=measured,UNCERTAIN)
    posted={}
    for scope,delta in (("account",used-ACCOUNT_START-spent),("key",personal-KEY_START-spent)):
        previous=count(ledger.get("posted",{}).get(scope,floor))
        guard(floor<=previous<=delta<=measured,MISMATCH)
        posted[scope]=delta
    account_hold=measured-posted["account"]
    key_hold=measured-posted["key"]
    remaining=total-used
    available=max(0,remaining-account_hold)
    if key_limit is not None:
        available=min(available,max(0,key_limit-personal-key_hold))
    return dict(provider=remaining,available=available,posted=posted,
                settled=min(posted.values()),accountHold=account_hold,keyHold=key_hold)


def eligible(order,available=None):
    guard(order.get("policy")==POLICY and "cap" not in order)
    p=t.profile(order["profile"].copy())
    spec=specification(p,order,str(UUID(order["id"])))
    guard(all(order[k]==v for k,v in spec.items()) and order["purpose"]=="Discovery"
          and not any(k in order for k in ("cancel","authorize","invalidated"))
          and order["estimated"]>0)
    if available is not None:guard(count(available)>0,LIMIT)


def check_active(db,order,token=None):
    from tools.campaigns import current_order
    active=current_order(db)
    guard(active and active["workspace"]==db["workspace"] and binding(active)==binding(order),SYNC)
    guard(not active.get("cancel"),STOPPED)
    if token:guard(active.get("authorize",{}).get("seal")==token,SYNC)
    return active


def review_result(row,cfg,p):
    place=row["fields"]["address"]
    city=lead_rank.address_city(str(place["value"]),cfg)
    import re
    post=re.search(r"(?<!\d)(\d{5})\s+"+re.escape(city or "")+r"\s*$",str(place["value"]),re.I)
    local=bool(row["local"] and place.get("status")=="Verified" and city and post and area_market.allowed(area_market.places(cfg).get(city,city),post[1],cfg))
    from tools.municipalities import resolve
    selected=resolve(p["city"])
    if selected["disambiguated"] and not (post and post[1]==selected["seat"]):local=False
    geography="City" if city in lead_facts.cities(cfg.city) else "Surrounding region"
    item=t.evaluate(dict(row,local=local,geography=geography),p,[])
    return dict(geography=geography,accepted=local,company=row["company"],site=place["value"] if local else "Verify workplace",
                status=item["status"] if local else "Location unresolved",missing=item["gaps"],
                source=place.get("url") or row["fields"]["website"].get("url"),holds=item["holds"],
                score=item["score"],coverage=item["coverage"])


class Attended:
    """One new attended order only. Reuse the basic worker, with no legacy grant or publication mutations."""
    def __init__(self,order,read,client,prior,ledger):
        self.order,self.read,self.client,self.prior,self.ledger=order,read,client,prior,ledger
        self.id=order["id"]
        self.token=secrets.token_hex(32)
        self.source=source_pin()
        self.job=dict(binding=binding(order),state="Approval required",until=time.time()+180,results=[],
                      reserved=0,spent=0,duplicates=0,screened=0)
        self.deadline=time.monotonic()+180
        self.seen=set()
        self.hits=set()
        self.checked=set()
        self.pages={}
        self.last_meter=0
        self.report=None
        self.job.update(usageChecks=0,candidateErrors=[],researchRows={})
        for metric in ("discovery","targeted","extract"):
            self.job[metric+"Requests"]=self.job[metric+"Credits"]=0
        self.identities=set()
        self.cfg=configuration(order,order["sectors"][0])
        self.last_send=0
        self.job.update(repeatHits=0,evidence=[],rejected=0,added=0,rawResults=0,searches=0,extracted=0,audit=[])
        self.subject=None

    def publish(self,state):
        self.job.update(state=state,seen=time.time())
        save(path(self.order),self.job)

    def provider_failure(self,endpoint,response):
        from http import HTTPStatus
        code=response.status_code
        category=HTTPStatus(code).phrase if code in HTTPStatus._value2member_map_ else "Unexpected response"
        method="GET" if endpoint=="usage" else "POST"
        retry=response.headers.get("Retry-After","")
        retry=int(retry) if retry.isascii() and retry.isdigit() and len(retry)<=6 else None
        problem=dict(endpoint=method+" /"+endpoint,status=code,response=category,
                     retryAfter=retry,at=t.stamp(),domain=self.subject["domain"] if self.subject and endpoint!="usage" else "")
        message=f"Provider rejected {method} /{endpoint} · HTTP {code} {category}."
        if code==429:message+=f" Wait at least {retry} seconds." if retry else " Wait for the provider rate limit to clear."
        if code in (401,403,432,433):message+=" Check account authorization and billing controls."
        self.job["providerError"]=problem
        return message

    def meter(self,*,recent=False):
        # A validated snapshot belongs to this worker only. Recalculate both
        # limits against every new receipt, even between remote readings.
        fresh=not recent or self.report is None or time.monotonic()-self.last_meter>=METER_INTERVAL
        if fresh:
            now=time.time()
            reads=[r for r in self.ledger.get("usageReads",[]) if now-r<601]
            guard(len(reads)<10,"GET /usage check limit reached. Wait ten minutes before a new operator check.")
            self.ledger["usageReads"]=reads+[now]
            save(JOURNAL,self.ledger)
            self.job["usageChecks"]+=1
            try:
                response=self.client.get("/usage",headers={"Cache-Control":"no-cache"})
                if not response.is_success:raise Halt(self.provider_failure("usage",response))
                report=response.json()
            except (Halt,RuntimeError):raise
            except httpx.HTTPError:raise Halt("GET /usage unavailable. Check connectivity before continuing.") from None
            except Exception:raise Halt(METER) from None
        else:report=self.report
        try:data=balance(report,self.prior,self.ledger)
        except Halt:raise
        except (ValueError,TypeError,KeyError,AttributeError):raise Halt(METER) from None
        if fresh:
            self.report=report
            self.last_meter=time.monotonic()
            self.job["verified"]=t.stamp()
        if data["posted"]!=self.ledger.get("posted"):
            self.ledger.update(posted=data["posted"],settled=data["settled"])
            if self.ledger["tickets"]:save(JOURNAL,self.ledger)
        self.job.update(available=data["available"],balance=data["provider"],
                        accountHold=data["accountHold"],keyHold=data["keyHold"],unsettled=False)
        return data["available"]

    def current(self,margin=0):
        guard(time.monotonic()+margin<self.deadline and time.time()+margin<self.job["until"],"Execution time limit reached. Review saved results and usage.")
        guard(self.source==source_pin(),INTEGRITY)
        check_active(self.read(),self.order,self.token)

    def request(self,job,endpoint,payload):
        guard(self.job["state"]=="Running" and self.id in self.ledger["used"])
        body=dict(include_usage=True)
        if endpoint=="search":
            query=payload["query"]
            if self.subject:
                guard(query in {employers.lookup(self.cfg,self.subject,n) for n in (0,1)}
                      or query in {lead_worker.targeted(self.cfg,self.subject,k,n) for k in ("address","website") for n in (0,1)})
                body["include_domains"]=[self.subject["domain"]]
            else:guard(query in self.order["queries"])
            body.update(query=query,search_depth="basic",country="germany",max_results=10,auto_parameters=False,
                        include_answer=False,include_raw_content=False)
        else:
            guard(endpoint=="extract" and self.subject and 1<=len(payload["urls"])<=5)
            urls=sorted(set(payload["urls"]))
            guard(all(destination(u) and employers.page_priority(u)<99 and lead_facts.related(destination(u),self.subject["domain"]) for u in urls))
            body.update(urls=urls,extract_depth="basic",format="text",timeout=10)
        digest=t.key(body)
        if digest in self.seen:return []
        spacing=self.cfg.domain_delay if self.subject else 0.8
        time.sleep(max(0,spacing-(time.monotonic()-self.last_send)))
        self.current(35)
        guard(self.meter(recent=True)>0 and self.job["spent"]<self.job["approved"],LIMIT)
        self.job["phase"]="Reviewing evidence" if self.subject else "Searching"
        self.current(33)
        ticket=dict(order=self.id,request=digest,at=t.stamp(),operation=endpoint,cost=None)
        self.ledger["tickets"].append(ticket)
        self.job["reserved"]+=1
        self.job["pending"]=True
        self.seen.add(digest)
        save(JOURNAL,self.ledger)
        self.publish("Running")
        self.current(32)
        metric="discovery" if not self.subject else "targeted" if endpoint=="search" else "extract"
        self.job[metric+"Requests"]+=1
        self.job["endpoint"]="POST /"+endpoint
        start=self.last_send=time.monotonic()
        raw=bytearray()
        error=None
        try:
            with self.client.stream("POST","/"+endpoint,json=body) as response:
                if not response.is_success:
                    error=self.provider_failure(endpoint,response)
                for chunk in response.iter_bytes(16384):
                    guard(len(raw)+len(chunk)<=1500000 and time.monotonic()-start<25)
                    raw.extend(chunk)
            data=json.loads(raw)
            cost=data["usage"]["credits"]
            guard(type(cost) is int and cost in (0,1))
        except (httpx.HTTPError,ValueError,KeyError,TypeError,Halt):
            raise Halt((error or "No valid receipt for POST /"+endpoint+".")+" "+UNCERTAIN) from None
        ticket["cost"]=cost
        save(JOURNAL,self.ledger)
        self.job["pending"]=False
        self.job["spent"]+=cost
        self.job[metric+"Credits"]+=cost
        # Debit the confirmed cost immediately without another provider call.
        self.job["available"]=min(self.job["available"]-cost,self.job["approved"]-self.job["spent"])
        self.job["unsettled"]=self.job.get("unsettled",False) or bool(cost)
        self.publish("Running")
        if error:
            guard(self.subject and response.status_code in (400,404,410,422),error)
            self.job["candidateErrors"].append(self.job.pop("providerError"))
            raise CandidateFailure(error)
        if self.subject is None:
            guard(isinstance(data.get("results"),list) and len(data["results"])<=12,"Unexpected discovery response size. Inspect the receipt before continuing.")
            return employers.screen(data,self.cfg,self.job,self.hits)
        if not isinstance(data.get("results"),list):
            raise CandidateFailure("Provider returned no usable "+endpoint+" results with its receipt.")
        if endpoint=="extract" and data.get("failed_results"):
            self.subject["source_error"]="Provider could not extract one or more company pages"
        try:
            return compact(dict(results=[r for r in data["results"][:12] if isinstance(r,dict)]),endpoint,directory=True)
        except (ValueError,KeyError,TypeError,AttributeError):
            raise CandidateFailure("Invalid company page data in "+endpoint+" response.") from None

    def extract(self,profile,hits):
        # Only URLs actually returned for this employer can be checked.
        domain=profile["domain"]
        urls=sorted({h["url"] for h in hits if h["source"]=="search"
                     and employers.page_priority(h["url"])<99 and lead_facts.related(destination(h["url"]),domain)}-self.checked,
                    key=lambda u:(employers.page_priority(u),u))[:5]
        if not urls:return []
        self.checked.update(urls)
        pages=self.request({},"extract",{"urls":urls})
        usable=[]
        for page in pages:
            reason=employers.risk(page) if page["url"] in urls else "Extraction returned a different URL"
            if reason:profile["source_error"]=reason
            else:usable.append(page)
        return usable

    def enrich_workplace(self,profile):
        """Verify the site first. Analyze the collected pages without a commercial cutoff."""
        cfg=self.cfg
        pages=self.pages.setdefault(profile["domain"],[])
        pages.extend(h for h in profile["seeds"] if employers.page_priority(h["url"])<99 and h not in pages)
        pages.extend(self.extract(profile,pages))
        def evaluate():
            identity=employers.confirm(profile,pages)
            if identity:return None,dict(accepted=False,reason=identity)
            # Only direct site content bearing this identity can establish the workplace.
            company=dict(profile,seeds=pages)
            facts=lead_facts.analyze(company,cfg)
            row=dict(lead_rank.project(company,facts,cfg),attended_discovery=True)
            self.job["researchRows"][profile["domain"]]=row
            result=review_result(row,cfg,self.order["profile"])
            if not result["accepted"]:
                address=row["fields"]["address"]
                result["reason"]=("Conflicting workplace addresses" if address["status"]=="Conflicting"
                                  else "No verified operating address in the selected area")
            return row,result

        row,result=evaluate()
        if not profile["name"]:return row,result
        languages=(0,1) if cfg.locale=="de+en" else (int(cfg.locale=="en"),)
        for language in languages:
            if result["accepted"] or result.get("reason","").startswith("Conflicting"):break
            query=employers.lookup(cfg,profile,language)
            hits=self.request({},"search",{"query":query})
            own=[h for h in hits if lead_facts.related(destination(h["url"]),profile["domain"])
                 and employers.page_priority(h["url"])<99 and not employers.risk(h)]
            pages.extend(own)
            pages.extend(self.extract(profile,own))
            row,result=evaluate()
        return row,result

    def discover(self):
        # One page at a time. Never prefetch a sector after the workplace target.
        for sector in self.order["sectors"]:
            self.cfg=configuration(self.order,sector)
            for query in terms(self.cfg,self.order):
                self.subject=None
                self.job["phase"]="Searching"
                self.publish("Running")
                profiles=self.request({},"search",{"query":query})
                self.job["phase"]="Reviewing evidence"
                for profile in profiles:self.record_identity(profile)
                self.publish("Running")
                yield from profiles

    def record_identity(self,profile):
        if profile["name"]:
            self.identities.add(lead_worker.key(profile["name"]))
            self.job["extracted"]=len(self.identities)

    def run(self):
        o=self.order
        self.current()
        available=self.meter()
        guard(available==self.job["approved"],MISMATCH)
        eligible(o,available)
        self.current()
        guard(self.id not in self.ledger["used"])
        self.ledger["used"][self.id]=dict(binding=binding(o),source=self.source,at=t.stamp(),approved=available)
        save(JOURNAL,self.ledger)
        self.publish("Running")
        known,_=t.publication(o["workspace"],o["profile"]["city"])
        db=self.read()
        saved=inventory(known,db,o["workspace"],o["profile"]["city"])
        from tools.city_records import queue
        previous={r["domain"] for r in queue(db,o["workspace"],o["profile"]["city"],saved)
                  if r["reviewed"] and r["order"]!=self.id}
        seen={workplace(r) for r in saved}
        names={name for name,place in seen if place}
        processed=set()
        reviewed=set()
        for profile in self.discover():
            self.current()
            self.job["screened"]+=1
            name=lead_worker.key(profile["name"] or "")
            pages={s["url"] for s in profile.get("seeds",[])}
            if profile["id"] in previous:
                self.job["duplicates"]+=1
                employers.note(profile,"Duplicate","Already in Research Required · review saved evidence")
                continue
            if profile["id"] in processed or name in names or (profile["id"] in reviewed and pages<=self.checked):
                self.job["duplicates"]+=1
                employers.note(profile,"Duplicate","Employer or domain already reviewed")
                continue
            self.job["phase"]="Reviewing evidence"
            self.publish("Running")
            self.subject=profile
            reviewed.add(profile["id"])
            try:
                row,result=self.enrich_workplace(profile)
            except CandidateFailure as exc:
                row,result=None,dict(accepted=False,reason=str(exc))
            self.record_identity(profile)
            name=lead_worker.key(profile["name"] or "")
            if result["accepted"]:
                identity=workplace(row)
                guard(all(identity),INVALID)
                if identity in seen or identity[0] in names:
                    result["status"]="Existing employer"
                    self.job["duplicates"]+=1
                    employers.note(profile,"Duplicate","Employer already in this campaign")
                else:
                    self.job["added"]+=1
                    seen.add(identity)
                    names.add(identity[0])
                    self.job["evidence"].append(dict(row,geography=result["geography"]))
                    employers.note(profile,"Verified","Employer and local workplace verified")
                processed.add(profile["id"])
            else:
                self.job["rejected"]+=1
                employers.note(profile,"Rejected",result.get("reason","Location unresolved"))
            if row is not None:self.job["results"].append(result)
            self.ledger["used"][self.id].setdefault("matches",[]).append(
                dict(city=o["profile"]["city"],name=name,domain=profile["id"]))
            save(JOURNAL,self.ledger)
            self.publish("Running")
            if self.job["added"]>=o["target"]:
                for hit in self.job["audit"]:
                    if hit["outcome"]=="Pending":
                        hit.update(outcome="Deferred",reason="Workplace target reached before review")
                return
        self.job["reason"]="Reviewed searches exhausted before the requested number of new workplaces was verified."

    def wait(self):
        self.job["token"]=self.token
        self.job["until"]=time.time()+180
        self.deadline=time.monotonic()+180
        while time.monotonic()<self.deadline and time.time()<self.job["until"]:
            current=check_active(self.read(),self.order)
            if current.get("authorize"):
                guard(current["authorize"]["seal"]==self.token,SYNC)
                guard(time.monotonic()<self.deadline and time.time()<self.job["until"],EXPIRED)
                duration=self.order["minutes"]*60
                self.deadline=time.monotonic()+duration
                self.job["until"]=time.time()+duration
                self.run()
                self.current()
                self.meter()
                save(JOURNAL,self.ledger)
                self.current()
                return self.publish("Completed")
            self.publish("Ready")
            time.sleep(1)
        raise Halt(EXPIRED)


def main():
    import os, sys
    from app import demo_paths
    from tools.campaigns import Campaigns, current_order
    guard(not os.getenv("GROWTH_ISOLATED_TEST") and not os.getenv("GROWTH_SEALED_RESEARCH"))
    from tools.research_review import verify_build, operate
    verify_build()
    store.PRIVATE=demo_paths.resource("bb_s82_stage")
    ws=str(lead_pilot.workspace())
    campaign=Campaigns()
    read=lambda:campaign.read(ws)
    order=current_order(read())
    if sys.argv[1:]==["check"]:
        held,spent=historical(ws)
        print("Source and operator verified. Closed regional reservations",held,"measured",spent)
        print("No provider requests or grants. Live discovery requires separate approval.")
        return
    guard(sys.argv[1:]==["review"])
    guard(order and order["workspace"]==ws)
    eligible(order)
    operate(order,read,console=True)


if __name__=="__main__":
    try:main()
    except (Exception,KeyboardInterrupt):
        raise SystemExit("Stopped. Check the prepared order, protected balance and local worker. Do not retry uncertain charges.") from None

