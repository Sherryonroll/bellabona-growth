"""Sealed supplementary orders for one closed, reviewed cohort. No general search interface."""
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import time
from uuid import UUID

from app.gpu import lock
from app.research import area_control,lead_account as acct,lead_pilot,pilot,store
from app.research.provider import Tavily,Gap,compact
from app.research.commercial_reading import owner
from app.research.evidence import HOSTILE
from tools.workplace_sources import baseline,archive,load,write

CAP=80
STEP=20
# No private facts, recipient names, job applicant data or model-written query fragments.
FOCUS={
    "staff":'"{town}" "Mitarbeitende" am Standort Hauptsitz Beschäftigte vor Ort in Zahlen',
    "scale":'"{town}" Mitarbeitende Standort Beschäftigtenzahl Umwelterklärung Mitarbeiter vor Ort Werk Nachhaltigkeit',
    "people":'"{town}" Ansprechpartner Personalabteilung Personalleitung People Culture HR Manager Standortleitung',
    "board":'Geschäftsführung Management Leitung Personal Betrieb Verwaltung Einkauf Team Vorstand',
    "dining":'"{town}" Betriebsgastronomie Kantinen Betriebsrestaurant Mitarbeiterrestaurant Essenszuschuss Mitarbeitervorteile',
    "routine":'"{town}" gemeinsames Mittagessen Essensgutscheine Lunch Teamküche tägliche Verpflegung Mitarbeiter',
    "hiring":'"{town}" Stellenausschreibung HR Personal Büromanagement Office Manager Standort Dezember 2026',
    "move":'"{town}" Standort Umzug Büro Eröffnung Erweiterung Neubau 2026',
    "business":'"{town}" Geschäftsfelder Produkte Unternehmensprofil Produktion Leistungen',
}
FLAGS=("auto_topup","auto_recharge","paygo_enabled","pay_as_you_go_enabled","auto_recharge_enabled","auto_topup_enabled")

def capacity(report,held,spent):
    if not (type(held) is type(spent) is int and held==spent and 0<=held<=CAP):
        raise Gap("Unsettled request or order limit.")
    a,k=report["account"],report["key"]
    safe=pilot.available(report,787+held,748+spent)
    if (a["current_plan"]!="Researcher" or a.get("paygo_limit",-1) not in (0,None)
        or any(a.get(f,False) is not False for f in FLAGS)
        or a["plan_usage"]-k["usage"]!=3 or not 749<=a["plan_usage"]<=749+spent):
        raise Gap("Previous spending not fully posted, billing changed or counter drift.")
    if k["limit"] is not None:safe=min(safe,k["limit"]-746-held)
    if safe<acct.FLOOR:raise Gap("Insufficient protected headroom.")
    return dict(account=a["plan_usage"],key=k["usage"],provider=1000-a["plan_usage"],safe=safe,paid=0,
                reserved=held,spent=spent,settled=a["plan_usage"]-749,available=min(CAP-held,safe-acct.FLOOR))

def ledger(ws):
    with store.tx(ws,worker=True) as db:
        past=area_control.totals(db)
        if (len(past)!=5 or any(not v["closed"] for v in past.values()) or
            sum(v["spent"] for v in past.values())!=435 or sum(v["held"] for v in past.values())!=435 or
            db.execute("select 1 from engine_grants where provider='tavily' and not closed").fetchone() or
            db.execute("select 1 from jobs where state in ('queued','running','paused')").fetchone() or
            db.execute("select 1 from budget where blocked_until>now()").fetchone()):
            raise Gap("Historical reservations, limits or work changed.")
        return {v["q"].casefold() for v in db.execute(
            "select body->>'query' q from regional_requests where body ? 'query'")}

def request_for(domain,topic,town):
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,70}\.[a-z]{2,12}",domain) or topic not in FOCUS:
        raise Gap("Unknown target")
    query=("site:"+domain+" "+FOCUS[topic].format(town=town))
    return dict(query=query,include_domains=[domain],country="germany",search_depth="basic",max_results=7,
                auto_parameters=False,include_answer=False,include_raw_content="text",include_usage=True)

def source_key():
    files=[f for name in ("app/research","tools") for f in Path(name).glob("*.py")]
    return sha256(b"".join(str(f).encode()+sha256(f.read_bytes()).digest() for f in sorted(files))).hexdigest()

def validate(order,scope,today):
    if (order["run"]!=scope["run"] or not order["billing_off"] or order["owner"]!=scope["owner"] or
        order["source"]!=source_key() or order["step"] not in range(1,1+CAP//STEP) or
        not 0<(datetime.fromisoformat(order["until"])-today).total_seconds()<=1800):
        raise Gap("Stale, unmatched or expired order.")

def protected_read(provider,folder,held,ws):
    ledger(ws)
    previous=sorted(folder.glob("Check-*.json"))
    if sum(time.time()-v.stat().st_mtime<600 for v in previous)>=8:raise Gap("Account cooldown")
    response=provider.client.get("/usage",headers={"Cache-Control":"no-cache"}).raise_for_status().json()
    info=capacity(response,held,held)
    if previous and info["account"]<max(load(v)["account"] for v in previous):raise Gap("Counter decreased.")
    write(folder/f"Check-{len(previous):03}.json",dict(info,at=datetime.now(timezone.utc).isoformat()))
    return info

def read_ticket(folder,idx):
    file=folder/f"Receipt-{idx:03}.json"
    ticket=load(folder/f"Hold-{idx:03}.json")
    if not file.exists():raise Gap("Uncertain dispatch. Retain the full liability.")
    record=load(file)
    if (record["key"]!=ticket["key"] or record["cost"]!=1 or record["run"]!=ticket["run"] or
        record["identity"]!=ticket["identity"]):raise Gap("Receipt mismatch")
    return record

def run_batch(provider,order):
    from app.research.area_market import place,core
    from app.research.lead_permit import Config
    batch,scope=baseline()
    cfg=Config.model_validate(batch["run"]["config"])
    _,evidence=archive()
    folder=evidence/"Orders"
    ws=lead_pilot.workspace()
    validate(order,scope,datetime.now(timezone.utc))
    if (acct.history(inventory=True)!=load(evidence/"Operational-before.json") or
        not order["billing_off"] is True or lead_pilot.selected() or UUID(scope["owner"])!=ws):
        raise Gap("Unexpected worker, billing or historical account state.")
    order_id=order["step"]
    if (folder/f"Closed-{order_id}.json").exists():raise Gap("Order closed.")
    prior_count=len(list(folder.glob("Hold-*.json")))
    if prior_count!=(order_id-1)*STEP or not 0<len(order["targets"])<=STEP:
        raise Gap("Bad batch or unresolved worker.")
    seen=ledger(ws)
    for i in range(prior_count):
        record=read_ticket(folder,i)
        if record["run"]!=scope["run"]:raise Gap("Scope drift")
        seen.add(record["query"].casefold())
    if order_id>1:
        prior=load(folder/f"Closed-{order_id-1}.json")
        if not prior.get("balance") or not order.get("yield_review"):raise Gap("Yield review required")
    approved=load(evidence/"Targets.json")
    if approved["run"]!=scope["run"] or approved["owner"]!=scope["owner"]:raise Gap("Target scope changed")
    by_id={r["id"]:r for r in batch["rows"]}
    planned=[]
    for domain,topic in order["targets"]:
        if domain not in scope["domains"] or topic not in approved["eligible"].get(domain,[]):
            raise Gap("Unreviewed target")
        town=place(by_id[domain]["fields"]["address"]["value"],cfg) or core(cfg.city)
        body=request_for(domain,topic,town)
        if body["query"].casefold() in seen:raise Gap("Repeated query")
        seen.add(body["query"].casefold())
        planned.append((domain,topic,body))
    balance=protected_read(provider,folder,prior_count,ws)
    if balance["available"]<len(planned):raise Gap("Insufficient free capacity.")
    begin=time.monotonic()
    for i,(domain,topic,body) in enumerate(planned,prior_count):
        validate(order,scope,datetime.now(timezone.utc))
        if time.monotonic()-begin>180 or balance["safe"]-(i-prior_count)-1<acct.FLOOR or i>=CAP:
            raise Gap("Expired batch or exhausted balance.")
        ledger(ws)
        key=sha256(json.dumps(body,sort_keys=True).encode()).hexdigest()
        hold=dict(run=scope["run"],identity=domain,topic=topic,query=body["query"],key=key,
                  at=datetime.now(timezone.utc).isoformat(),cost=1)
        # Exclusive, durable debit before any dispatch. Ambiguous responses are never retried.
        write(folder/f"Hold-{i:03}.json",hold)
        if load(folder/f"Hold-{i:03}.json")!=hold:raise Gap("Reservation mismatch")
        start=time.monotonic()
        raw=bytearray()
        with provider.client.stream("POST","/search",json=body) as response:
            if response.status_code!=200:raise Gap("Provider stopped. Preserve hold.")
            for part in response.iter_bytes(16384):
                if len(raw)+len(part)>6_000_000 or time.monotonic()-start>32:raise Gap("Read limit")
                raw.extend(part)
        data=json.loads(raw)
        cost=data.get("usage",{}).get("credits")
        if type(cost) is not int or cost!=1:raise Gap("Unexpected billing. Preserve hold.")
        docs=compact(data,"extract",directory=True)+compact(data,"search",directory=True)
        docs=[dict(p,identity=domain,origin="Metered employer search",method="Tavily basic "+p["source"])
              for p in docs if owner(p["url"],domain) and p["text"] and not HOSTILE.search(p["text"])]
        write(folder/f"Receipt-{i:03}.json",dict(hold,documents=docs,elapsed=round(time.monotonic()-start,2)))
        read_ticket(folder,i)
        if (i+1)%5==0:print("Confirmed free requests",i+1,flush=True)
        time.sleep(max(0,0.85-(time.monotonic()-start)))
    balance=protected_read(provider,folder,prior_count+len(planned),ws)
    write(folder/f"Closed-{order_id}.json",dict(balance=balance,at=datetime.now(timezone.utc).isoformat()))
    print(balance)

def main(expected):
    with lock("research-worker") as held,acct.exclusive():
        if not held:raise Gap("Worker busy")
        _,folder=archive()
        orders=[f for f in (folder/"Orders").glob("Proposed-*.json") if sha256(f.read_bytes()).hexdigest()==expected]
        if len(orders)!=1:raise Gap("Order changed")
        raw=orders[0].read_bytes()
        if sha256(raw).hexdigest()!=expected:raise Gap("Order changed")
        secret=sys.stdin.buffer.read(513).decode("ascii").strip()
        if not secret.startswith("tvly-") or len(secret)>512:raise Gap("Credential unavailable")
        provider=Tavily(secret,metered=True)
        del secret
        try:run_batch(provider,json.loads(raw))
        except Gap as exc:raise SystemExit(str(exc)) from None
        except Exception as exc:raise SystemExit("Protected order stopped: "+type(exc).__name__) from None
        finally:provider.client.close()
