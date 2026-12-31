"""Attended discovery. The console owns the private seal, account lock and durable usage journal.
Browser actions can acknowledge an existing seal or stop work, never create a permit.
"""
import json
import secrets
import time
from uuid import UUID
from hashlib import sha256

from app.core import ROOT
from app.gpu import lock
from app.research import area_control, area_market, lead_account, lead_facts, lead_pilot, lead_rank, lead_worker, store
from app.research.provider import Tavily, compact, destination
from app.voice.archive import dpapi, write_private
from tools import targeting as t
from tools.order95 import specification, configuration, terms
from tools.city_records import inventory, workplace

HOME=ROOT.parent/"private"/"rehearsal"
JOURNAL=HOME/"research951.dpapi"
FINAL=("Completed","Failed","Stopped")


class Halt(Exception):
    pass


def guard(condition):
    if not condition:raise Halt()


def load(path):
    guard(path.resolve()==path)
    return json.loads(dpapi(path.read_bytes()))


def save(path,data):
    guard(path.resolve()==path)
    write_private(path,json.dumps(data,default=str).encode())


def binding(order):
    return t.key({k:v for k,v in order.items() if k not in ("authorize","cancel","invalidated")})


def path(order):
    return HOME/("progress-"+binding(order)+".dpapi")


def inspect_order(order,test=False):
    if order["purpose"]!="Discovery":
        return dict(state="Preparation only",reason="Refresh and missing-field work require a separate reviewed source list.")
    if order["estimated"]>order["cap"]:
        return dict(state="Insufficient available allowance",reason="Reduce the industries or target, or increase the limit within 15.")
    result=dict(state="Approval required",reason="Run the independent operator check, then refresh here.")
    if test or not path(order).exists():
        if order.get("authorize"):return dict(state="Failed",reason="Missing worker record. Reconcile before continuing.")
        return result
    try:
        job=load(path(order))
        guard(job["binding"]==binding(order))
        if job["state"] not in FINAL and not (0<=time.time()-job["seen"]<45 and time.time()<job["until"]):
            return dict(state="Stopped",reason="Worker offline or review expired. Check usage before preparing another order.")
        if order.get("authorize") and job["state"]=="Ready":job["state"]="Starting"
        if order.get("cancel") and job["state"] not in FINAL:job["state"]="Stopping"
        job.pop("evidence",None)
        if job["state"]!="Ready":job.pop("token",None)
        return job
    except Exception:
        return dict(state="Failed",reason="Check the protected worker record before continuing.")


def source_pin():
    root=ROOT.parent
    inputs=sorted([*ROOT.glob("research/*.py"),*(root/f for f in (
        "Review-Discovery.ps1","tools/discovery951.py","tools/campaigns.py","tools/order95.py","tools/unified.py",
        "tools/targeting.py","tools/municipalities.py","tools/gv100.json","tools/city_records.py","app/gpu.py","app/voice/archive.py","app/voice/vault.py","app/demo_paths.py",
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


def balance(report,prior,ledger):
    held,spent=prior
    tickets=ledger["tickets"]
    guard(all(type(a.get("cost")) is int and a["cost"] in (0,1) for a in tickets))
    spent+=sum(a["cost"] for a in tickets)
    data=area_control.balance(report,held+len(tickets),spent,0)
    # No extra dispatch when account counters are delayed or another key was used.
    guard(data["settled"]==spent)
    return data


def eligible(order,available):
    p=t.profile(order["profile"].copy())
    spec=specification(p,order,str(UUID(order["id"])))
    guard(all(order[k]==v for k,v in spec.items()) and order["policy"]=="9A.5.1"
          and order["purpose"]=="Discovery" and not any(k in order for k in ("cancel","authorize","invalidated"))
          and 0<order["estimated"]<=order["cap"]<=min(15,available))


def check_active(db,order,token=None):
    from tools.campaigns import current_order
    active=current_order(db)
    guard(active and active["workspace"]==db["workspace"] and binding(active)==binding(order) and not active.get("cancel"))
    if token:guard(active.get("authorize",{}).get("seal")==token)
    return active


def review_result(row,cfg,p):
    place=row["fields"]["address"]
    city=lead_rank.address_city(str(place["value"]),cfg)
    import re
    post=re.search(r"(?<!\d)(\d{5})\s+"+re.escape(city or "")+r"\s*$",str(place["value"]),re.I)
    local=bool(row["local"] and city and post and area_market.allowed(area_market.places(cfg).get(city,city),post[1],cfg))
    from tools.municipalities import resolve
    selected=resolve(p["city"])
    if selected["disambiguated"] and not (post and post[1]==selected["seat"]):local=False
    geography="City" if city in lead_facts.cities(cfg.city) else "Surrounding region"
    item=t.evaluate(dict(row,local=local,geography=geography),p,[])
    return dict(geography=geography,accepted=local,company=row["company"],site=place["value"] if local else "Verify workplace",
                status=item["bucket"] if local else "Location unresolved",missing=item["gaps"],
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
        self.last_send=0
        self.job.update(repeatHits=0,evidence=[],rejected=0,added=0)
        self.subject=None

    def publish(self,state):
        self.job.update(state=state,seen=time.time())
        save(path(self.order),self.job)

    def meter(self):
        report=self.client.get("/usage",headers={"Cache-Control":"no-cache"}).raise_for_status().json()
        data=balance(report,self.prior,self.ledger)
        self.job.update(available=data["available"],balance=data["provider"],verified=t.stamp())
        return data["available"]

    def current(self,margin=0):
        guard(time.monotonic()+margin<self.deadline and time.time()+margin<self.job["until"])
        guard(self.source==source_pin())
        check_active(self.read(),self.order,self.token)

    def request(self,job,endpoint,payload):
        guard(self.job["state"]=="Running" and self.id in self.ledger["used"])
        body=dict(include_usage=True)
        if endpoint=="search":
            query=payload["query"]
            if self.subject:
                guard(query in {lead_worker.targeted(self.cfg,self.subject,k,n) for k in lead_worker.TARGET for n in (0,1)})
                body["include_domains"]=[self.subject["domain"]]
            else:guard(query in self.order["queries"])
            body.update(query=query,search_depth="basic",country="germany",max_results=10,auto_parameters=False,
                        include_answer=False,include_raw_content=False)
        else:
            guard(endpoint=="extract" and self.subject and 1<=len(payload["urls"])<=5)
            urls=sorted(set(payload["urls"]))
            guard(all(destination(u) and lead_facts.related(destination(u),self.subject["domain"]) for u in urls))
            body.update(urls=urls,extract_depth="basic",format="text",timeout=10)
        digest=t.key(body)
        if digest in self.seen:return []
        time.sleep(max(0,0.8-(time.monotonic()-self.last_send)))
        self.current(35)
        left=self.order["estimated"]-self.job["reserved"]
        guard(left>0 and self.meter()>=self.order["cap"]-self.job["reserved"])
        self.current(33)
        ticket=dict(order=self.id,request=digest,at=t.stamp(),operation=endpoint,cost=None)
        self.ledger["tickets"].append(ticket)
        self.job["reserved"]+=1
        self.seen.add(digest)
        save(JOURNAL,self.ledger)
        self.publish("Running")
        self.current(32)
        start=self.last_send=time.monotonic()
        raw=bytearray()
        with self.client.stream("POST","/"+endpoint,json=body) as response:
            response.raise_for_status()
            for chunk in response.iter_bytes(16384):
                guard(len(raw)+len(chunk)<=1500000 and time.monotonic()-start<25)
                raw.extend(chunk)
        data=json.loads(raw)
        cost=data["usage"]["credits"]
        guard(type(cost) is int and cost in (0,1))
        ticket["cost"]=cost
        save(JOURNAL,self.ledger)
        self.job["spent"]+=cost
        self.publish("Running")
        rows=compact(data,endpoint,directory=True)
        if self.subject is None:
            for row in rows:
                signature=(row["url"],row["text"])
                if signature in self.hits:self.job["repeatHits"]+=1
                self.hits.add(signature)
        return rows

    def run(self):
        o=self.order
        self.current()
        eligible(o,self.meter())
        guard(self.id not in self.ledger["used"])
        self.ledger["used"][self.id]=dict(binding=binding(o),source=self.source,at=t.stamp(),cap=o["cap"])
        save(JOURNAL,self.ledger)
        self.publish("Running")
        known,_=t.publication(o["workspace"],o["profile"]["city"])
        seen={workplace(r) for r in inventory(known,self.read(),o["workspace"],o["profile"]["city"])}
        processed=set()
        for sector in o["sectors"]:
            self.cfg=configuration(o,sector)
            self.subject=None
            work={}
            profiles,error=lead_worker.discover(work,self.cfg,self,reviewed_terms=terms(self.cfg,o))
            guard(not error)
            for profile in profiles:
                self.current()
                self.job["screened"]+=1
                name=lead_worker.key(profile["name"])
                if profile["id"] in processed:
                    self.job["duplicates"]+=1
                    continue
                processed.add(profile["id"])
                self.subject=profile
                doc=lead_worker.enrich(profile,self.cfg,{},self)
                guard(not doc["errors"])
                row=lead_rank.project(profile,doc,self.cfg)
                result=review_result(row,self.cfg,o["profile"])
                if result["accepted"]:
                    identity=workplace(row)
                    if identity in seen:
                        result["status"]="Existing workplace · evidence compared"
                        self.job["duplicates"]+=1
                    else:self.job["added"]+=1
                    seen.add(identity)
                    self.job["evidence"].append(dict(row,geography=result["geography"]))
                else:self.job["rejected"]+=1
                self.job["results"].append(result)
                self.ledger["used"][self.id].setdefault("matches",[]).append(
                    dict(city=o["profile"]["city"],name=name,domain=profile["id"]))
                save(JOURNAL,self.ledger)
                self.publish("Running")
                if len(self.job["results"])>=o["target"]:return

    def wait(self):
        self.job["token"]=self.token
        self.job["until"]=time.time()+180
        self.deadline=time.monotonic()+180
        while time.monotonic()<self.deadline and time.time()<self.job["until"]:
            current=check_active(self.read(),self.order)
            if current.get("authorize"):
                guard(current["authorize"]["seal"]==self.token)
                duration=self.order["minutes"]*60
                self.deadline=time.monotonic()+duration
                self.job["until"]=time.time()+duration
                self.run()
                self.current()
                self.meter()
                return self.publish("Completed")
            self.publish("Ready")
            time.sleep(1)
        raise Halt()



def main():
    import os, sys
    from app import demo_paths
    from tools.campaigns import Campaigns, current_order
    guard(not os.getenv("GROWTH_ISOLATED_TEST") and not os.getenv("GROWTH_SEALED_RESEARCH"))
    guard(source_pin()==(ROOT.parent/"Discovery-951.sha256").read_text().strip())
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
    eligible(order,15)
    with lock("research-worker") as held, lead_account.exclusive():
        guard(held)
        prior=historical(ws)
        ledger=load(JOURNAL) if JOURNAL.exists() else dict(workspace=ws,tickets=[],used={})
        guard(ledger["workspace"]==ws and order["id"] not in ledger["used"])
        secret=dpapi((lead_account.archive()/"s3-preflight"/"tavily.dpapi").read_bytes()).decode("ascii").strip()
        guard(secret.startswith("tvly-") and len(secret)<=512)
        with Tavily(secret,metered=True).client as client:
            del secret
            worker=Attended(order,read,client,prior,ledger)
            try:
                available=worker.meter()
            except Exception:
                worker.publish("Provider balance unavailable")
                raise
            if available<order["cap"]:
                worker.publish("Insufficient available allowance")
                raise Halt()
            worker.publish("Approval required")
            p=order["profile"]
            print("Reviewed source",worker.source)
            print("Order",order["id"],p["city"],p["persona"],order["area"],order["sectors"],order["language"])
            print("Companies",order["target"],"estimate",order["estimated"],"limit",order["cap"],
                  "minutes",order["minutes"],"reserve 100","available",available)
            print("Account balance",worker.job["balance"],"local staff",p["minimum"],"to",p["maximum"] or "open")
            print(*order["queries"],sep="\n")
            print("Only proceed with separate spending permission and confirmed pay-as-you-go and automatic top-ups OFF.")
            phrase="APPROVE "+order["id"][:8]
            if input("Type "+phrase+" to seal this order, or Enter to exit without dispatch: ").strip()!=phrase:
                return worker.publish("Stopped")
            try:
                guard(worker.source==source_pin())
                check_active(read(),order)
                eligible(order,worker.meter())
                print("Return to Discover, refresh progress and approve within three minutes. Keep this window open.")
                worker.wait()
                print("Completed. Review actual results in Discover.")
            except (Halt,KeyboardInterrupt):
                worker.publish("Stopped")
                raise
            except Exception:
                worker.publish("Failed")
                raise


if __name__=="__main__":
    try:main()
    except (Exception,KeyboardInterrupt):
        raise SystemExit("Stopped. Check the prepared order, protected balance and local worker. Do not retry uncertain charges.") from None

