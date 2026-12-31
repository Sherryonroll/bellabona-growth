"""Reversible campaign projection over sealed lead publications."""
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import re
from uuid import UUID

from app.campaign import PERSONAS, Selection
from app.core import Problem
from app.outreach import portfolio
from app.research import area_market, commercial, intelligence, lead_facts, lead_view, store

WEIGHTS = commercial.WEIGHTS
REQUIRED = lead_facts.REQUIRED
SECTORS = {
    "Technology": r"software|technology|\bit\b|information|cyber",
    "Manufacturing": r"manufactur|industrial|engineering|printing|production|machiner",
    "Logistics": r"logistic|transport|freight",
    "Professional services": r"professional|consult|staffing|advertising",
    "Financial services": r"insurance|bank|financ",
    "Healthcare": r"health|hospital|clinic|medical",
}
CANTEENS = ["Unknown","Confirmed absence","Existing canteen","Sufficient coverage","Partial coverage",
            "Limited hours","Uncovered shifts","Dissatisfaction","External provider","Contradictory"]
SIGNALS = ["Hiring","Expansion","New workplace","Benefits","Dissatisfaction","Meal gap","Purchasing","Supplier search"]
OPTIONS = dict(canteen=CANTEENS, industry=list(SECTORS)+["Other"], pattern=["Office","Hybrid","Shift","Night shift"],
               provider=["External provider","Internal provider","None verified"], signal=SIGNALS,
               authority=["Confirmed","Unconfirmed"], interest=["Expressed interest","No interest"],
               restriction=["Refusal","Suppression","Disqualified","Consent withdrawn"],
               meals=["Recurring meal","Meal requirement","No regular service"], subsidy=["Confirmed","None"],
               clearance=["Identity and internal review cleared"], coverage=["Uncovered shifts","All shifts covered"])
NUMBERS = ["workforce","global","attendance","uptake"]
CATEGORIES = list(OPTIONS)+NUMBERS+["buyer","address","hours"]
SOURCES = ["Company website","Official company document","Direct conversation","Email confirmation",
           "Authorised CRM record","Independent manual research","Other documented source"]
DIRECT = SOURCES[2:5]


def require(test, message="Check the submitted fields."):
    if not test:
        raise Problem(409,"campaign",message)


def key(value):
    return sha256(json.dumps(value,sort_keys=True,default=str).encode()).hexdigest()


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def defaults(city="Nuremberg",persona=PERSONAS[0],practice=False):
    return dict(city=city,persona=persona,practice=practice,area="Approved area" if city=="Nuremberg" else "Core city",radius=25,
                minimum=50,maximum=0,globalMin=0,globalMax=0,onsite=0,industries=[],signals=[],
                pattern="Any",canteen="Any",excludeFull=False,verified=False,named=False,roleMatch=False,authority=False,
                freshness=0,score=0,coverage=0,unknown="Research",weights=WEIGHTS.copy())


def profile(p):
    require(isinstance(p,dict) and p.keys()-{"towns"}==defaults().keys())
    if p.get("area")=="Selected towns":
        towns=p.get("towns")
        require(p["city"]=="Nuremberg" and type(towns)==list and towns and
                all(isinstance(v,str) for v in towns) and len(set(towns))==len(towns)
                and set(towns)<=area_market.market("Nuremberg",25).keys(),
                "Select at least one reviewed surrounding municipality.")
    else:p.pop("towns",None)
    sel=Selection(city=p["city"], persona=p["persona"])
    p.update(sel.model_dump())
    for name,value in defaults().items():
        v=p[name]
        require(type(v)==type(value))
        if type(v)==int:
            require(0<=v<=dict(radius=25,coverage=100,score=100,freshness=365).get(name,10000000))
    require(p["radius"]>=1 and (not p["maximum"] or p["maximum"]>=p["minimum"])
            and (not p["globalMax"] or p["globalMax"]>=p["globalMin"]), "Check the employee ranges and radius.")
    require(p["area"] in ["Core city","Approved area","Bounded towns","Selected towns"] and
            (p["area"]!="Bounded towns" or p["city"]=="Nuremberg") and
            p["unknown"] in ["Research","Strict","Include for research"] and
            p["pattern"] in ["Any"]+OPTIONS["pattern"] and p["canteen"] in ["Any"]+CANTEENS and
            set(p["industries"])<=SECTORS.keys() and set(p["signals"])<=set(SIGNALS))
    w=p["weights"]
    require(w.keys()==WEIGHTS.keys() and all(type(n)==int and 0<=n<=100 for n in w.values())
            and sum(w.values())==100,"Use whole weights totalling 100.")
    return p


def fact(value, source, excerpt, **kw):
    return dict(value=value,ref=source,url=source,excerpt=excerpt,retrieved=str(date.today()),
                status="Verified",confidence="High",**kw)


def practice_rows(city):
    for i,(name,staff,meal,industry) in enumerate([
        ("Atlas Demo",220,"Unknown","Technology"),("Example Logistics Demo",350,"Confirmed absence","Logistics"),
        ("Orbit Demo",460,"Uncovered shifts","Manufacturing"),("Elm Demo",170,"Confirmed absence","Healthcare"),
        ("Cedar Demo",560,"Existing canteen","Financial services")]):
        code="ABCDE"[i]
        company=name+" GmbH"
        data=dict(website=f"https://{code.lower()}.example.invalid",address=f"Demoweg {i+1}, {city}",
                  workforce=staff,industry=industry,canteen=meal,buyer="Alex Demo · HR Director",
                  authority="Confirmed",attendance=staff//2,meals="Meal requirement",pattern="Office",
                  clearance="Identity and internal review cleared")
        if i==1:data.update(signal="Supplier search",pattern="Shift")
        if i==2:data.update(hours="06:00–15:00, night shift starts 22:00",pattern="Night shift",coverage="Uncovered shifts")
        if i==3:data.update(restriction="Refusal")
        fields={k:fact(v,"Fictional dossier "+code+" / "+k,"Fictional site record confirms "+str(v)) for k,v in data.items() if v!="Unknown"}
        fields["buyer"].update(person="Alex Demo",role="HR Director",persona=PERSONAS[1])
        fields["workforce"].update(lower=staff,upper=staff)
        yield dict(id=code,company=company,local=True,geography="City",fields=fields,missing=[],
                   points={},current=[],practice=True,as_of=str(date.today()),score=None,rank=i+1)


def publication(ws,city):
    if city not in area_market.MARKETS:
        return [],"empty"
    with store.tx(UUID(ws)) as db:
        db.execute("set transaction read only")
        run=lead_view.latest(db,Selection(city=city,persona=PERSONAS[0]))
        if not run:return [],"empty"
        rows,digest,cfg=lead_view.result(db,run)
        require(cfg.provider!="fixture" and cfg.city==city,"Check the research scope.")
        # A daily freshness projection must not detach earlier verification history.
        for r in rows:r["publication_digest"]=digest
        return rows,str(run["id"])


def clean(value,n=3,limit=400):
    require(isinstance(value,str) and n<=len(value.strip())<=limit and not re.search(r"[\x00-\x1f<>]",value)
            and (not n or len(set(value.lower()))>=min(4,n)), "Provide a specific, factual reference and explanation.")
    return value.strip()


def verify(raw,p,actor,current):
    field=raw["field"]
    require(field in CATEGORIES and raw["source"] in SOURCES)
    require(raw["scope"]==("Company" if field=="global" else "Workplace"),"Verify the correct company or workplace scope.")
    day=date.fromisoformat(raw["date"])
    require(0<=(date.today()-day).days<=365,"Use a dated verification from the last year.")
    value=clean(raw["value"],1,140)
    if field in OPTIONS:require(value in OPTIONS[field])
    if field in NUMBERS:
        require(value.isdecimal() and 0<int(value)<=10000000,"Enter a positive whole number.")
        value=int(value)
    if field in ["authority","interest","clearance"]:
        require(raw["source"] in DIRECT,"Use direct confirmation or an authorised CRM record.")
    if field=="authority":
        require(current.get("buyer",{}).get("person") and not current["buyer"].get("conflict"),"Verify a named professional first.")
        require(current["buyer"].get("persona"),"Record the buyer and verified remit before confirming authority.")
    if field=="interest":
        require(current.get("buyer",{}).get("person") and not current["buyer"].get("conflict"),"Identify the buyer first.")
    if field=="restriction":
        require(raw["source"] in DIRECT,"Record the direct refusal or authorised restriction.")
    if field in ["hours","buyer","address"] and value.casefold() in ("unknown","n/a","none","unverified"):
        require(False,"Provide a verified value.")
    if field=="hours":require(re.search(r"\d{1,2}[:.]\d{2}",value),"Include opening or closing times.")
    if field=="buyer":
        require(portfolio.valid_identity(value) and len(value.split())>=2 and raw["persona"] in PERSONAS,
                "Enter a professional name and relevant role.")
    if field=="address":
        from tools.municipalities import resolve
        market=resolve(p["city"])
        names={p["city"],market["local"],*lead_facts.cities(p["city"])}
        terminal=next((name for name in names if re.search(r"\b"+re.escape(name)+r"\s*$",value,re.I)),None)
        postal=terminal and re.search(r"\b(\d{5})\s+"+re.escape(terminal)+r"\s*$",value,re.I)
        pattern=area_market.MARKETS.get(p["city"],("",r"\d{5}"))[1]
        valid=postal and re.fullmatch(pattern,postal[1]) and (not market["disambiguated"] or postal[1]==market["seat"])
        require(portfolio.valid_identity(value) and terminal and (p["practice"] or valid),
                "Confirm the operating address ending with a five-digit postcode and this city.")
    excerpt=clean(raw["excerpt"],20,700)
    require(len(excerpt.split())>=4 and len(set(excerpt.lower().split()))>=4,"Explain the finding in your own words.")
    if field=="canteen" and value!="Unknown":
        require(re.search(r"canteen|kantine|cater|meal|food|lunch|shift|break|mittag|essen|verpfleg|schicht",excerpt,re.I),
                "Describe the actual provision or coverage evidence.")
    if field=="interest" and value=="Expressed interest":
        require(raw["source"] in DIRECT and re.search(r"interes|requested|asked|angefragt|wünscht",excerpt,re.I),
                "Cite the named buyer’s explicit expression of interest.")
    if field=="workforce" and current.get("global",{}).get("value") and not current["global"].get("conflict"):
        require(value<=current["global"]["value"],"Local workforce cannot exceed the verified company total.")
    if field in NUMBERS:require(str(value) in excerpt,"Include the verified figure in the supporting explanation.")
    ref=clean(raw["reference"],5,180)
    if raw["source"]==SOURCES[0]:
        require(re.fullmatch(r"https://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(/[^\s]*)?",ref),"Give the exact HTTPS page reference.")
    event=dict(field=field,value=value,source=raw["source"],reference=ref,scope=raw["scope"],excerpt=excerpt,
               date=str(day),notes=clean(raw["notes"],0),reason=clean(raw["reason"],10),operator=actor,at=stamp())
    if field=="buyer":event.update(persona=raw["persona"],person=value,role=raw["persona"])
    old=current.get(field,{})
    different=old.get("value") not in [None,"Unknown",value]
    if field=="buyer" and old.get("person")==value:
        different=bool(old.get("persona") and old["persona"]!=raw["persona"])
    if field=="workforce" and old.get("status")=="Supported estimate":
        different=not (old.get("lower") and old.get("upper") and old["lower"]<=value<=old["upper"])
    resolving=raw.get("resolve") is True
    if resolving:
        require(old.get("conflict") and value!="Contradictory" and len(event["reason"])>=24,
                "Resolve an existing conflict with a documented reconciliation.")
    event["conflict"]=value=="Contradictory" or bool(not resolving and (different or old.get("conflict")))
    event["resolution"]=resolving
    return event


def effective(row,events):
    fields={}
    for k,item in row["fields"].items():
        if item.get("status") in lead_facts.VALID and item.get("ref") and k not in row["missing"]:
            fields[k]=dict(item)
        elif item.get("status")=="Conflicting":
            fields[k]=dict(item,conflict=True)
    if fields.get("canteen",{}).get("value")=="Confirmed canteen":
        fields["canteen"]["value"]="Existing canteen"
    for e in events:
        k=e["field"]
        if k=="buyer":
            fields.pop("authority",None)
            fields.pop("interest",None)
        if k=="address" and e["value"]!=fields.get("address",{}).get("value"):
            for name in list(fields):
                if name not in ("website","industry","global","restriction"):fields.pop(name)
        entry=dict(e,url=e["reference"],retrieved=e["date"],ref=key(e["reference"]),status="Verified",confidence="Operator verified")
        if k=="workforce":entry.update(lower=e["value"],upper=e["value"])
        fields[k]=entry
    return fields


def age(item):
    try:return (date.today()-date.fromisoformat(str(item.get("published") or item["retrieved"])[:10])).days
    except (ValueError,KeyError):return 99999


def evaluate(r,p,events):
    fields=effective(r,events)
    conflicts=[k for k,v in fields.items() if v.get("conflict")]
    f={k:v for k,v in fields.items() if k not in conflicts and v.get("value")!="Unknown"}
    get=lambda k:f.get(k,{}).get("value")
    meal=get("canteen") or "Unknown"
    buyer=f.get("buyer",{})
    person=buyer.get("person")
    if not person:f.pop("buyer",None)
    local=bool(r["local"] and get("address") and get("website") and not r.get("identity_conflict")
               and not r.get("ambiguous"))
    staff=f.get("workforce",{})
    lo,hi=staff.get("lower"),staff.get("upper")
    gaps=[k for k in REQUIRED if k not in f or k=="address" and not local]
    pct=round(100*(6-len(gaps))/6)
    authority=bool(person and get("authority")=="Confirmed" and age(f["authority"])<=365)
    role_match=bool(person and (buyer.get("persona")==p["persona"] or
                           re.search(intelligence.PERSONAS[p["persona"]],buyer.get("role") or "",re.I)))
    verified=bool(authority and buyer.get("persona")==p["persona"])
    sector=next((k for k,v in SECTORS.items() if re.search(v,str(get("industry")),re.I)), "Other" if get("industry") else None)
    if get("industry") in SECTORS:sector=get("industry")
    flags=set()
    for e in r.get("current",[]):
        for label,pat in zip(SIGNALS,["hir|vacan|job","expan","mov|relocat","benefit","dissatisf","meal gap","purchas","supplier"]):
            if re.search(pat,e.get("value",""),re.I):flags.add(label)
    if get("signal"):flags.add(get("signal"))
    if get("subsidy")=="Confirmed" or get("meals") in ("Subsidy","Meal subsidy"):flags.add("Benefits")
    if meal=="Dissatisfaction":flags.add(meal)
    if meal in ("Partial coverage","Uncovered shifts") or get("coverage")=="Uncovered shifts":flags.add("Meal gap")
    incumbent=meal in ("Existing canteen","Sufficient coverage","External provider") or get("provider")=="External provider" or get("meals") in ("External lunch provision","On-site catering","External catering")
    full=meal=="Sufficient coverage"
    gap=not full and (meal=="Confirmed absence" and not incumbent or "Meal gap" in flags)
    if meal=="Confirmed absence" and get("coverage")=="All shifts covered":
        gap=False
    clear=bool(get("clearance"))
    if (get("coverage")=="All shifts covered" and meal=="Uncovered shifts" or
        full and get("coverage")=="Uncovered shifts"):
        conflicts.append("shift coverage inconsistency")
        gap=False
    points=dict(r["points"])
    base={k:points.get(k,0) for k in WEIGHTS}
    touched={e["field"] for e in events}
    new=r.get("practice")
    if "address" in touched:
        base=dict.fromkeys(WEIGHTS,0)
    if new or "workforce" in touched:
        base["workforce"]=0 if not lo or lo<50 else 18 if lo>500 else 25 if lo>=100 else 20
    if new or touched & {"attendance","industry"}:
        base["workplace"]=15 if get("attendance") else 8 if sector in ("Technology","Financial services","Professional services") else 5 if sector else 0
    if new or touched & {"canteen","meals","coverage","provider","subsidy"}:
        base["lunch"]=0 if not gap or conflicts else 12 if "Meal gap" in flags else 20 if get("meals")=="Recurring meal" or get("subsidy")=="Confirmed" else 15
    if new or touched & {"buyer","authority"}:
        base["buyer"]=10 if verified else 5 if person else 0
    elif p["persona"]!=PERSONAS[0] and person:
        base["buyer"]=8 if role_match else min(base["buyer"],5)
    if new:base["geography"]=10
    if new or "signal" in touched:
        base["timing"]=10 if get("signal") and age(f["signal"])<=90 else 5 if get("signal") else 0
    if new or touched & set(REQUIRED):
        base["evidence"]=min(10,2*len({f[k]["url"] for k in REQUIRED if k in f}))
    components={k:round(p["weights"][k]*base[k]/v,2) for k,v in WEIGHTS.items()}
    score=max(0,round(sum(components.values())+points.get("caution",0)))
    if full or incumbent and not gap or "incumbent" in points and not gap or any(e.get("direction")=="caution" for e in r.get("current",[])):
        score=min(score,35)
    if not touched and not new and not r.get("attended_discovery") and p["persona"]==PERSONAS[0] and p["weights"]==WEIGHTS:score=r["score"]
    no,unknown=[],[]
    def test(active,known,match,label):
        if active and not (known and match):(no if known else unknown).append(label)
    towns=p.get("towns",[]) if p["area"]=="Selected towns" else (
        area_market.market(p["city"],p["radius"]) if p["area"]=="Bounded towns" else {})
    nearby=any(re.search(r"\b\d{5}\s+"+re.escape(town)+r"\s*$",str(get("address")),re.I) for town in towns)
    test(True,local,p["area"]=="Approved area" or r.get("geography")=="City" or nearby,"Geographic scope")
    for low,high,a,b,label in [(lo,hi,p["minimum"],p["maximum"],"Local staff"),
                               (get("global"),get("global"),p["globalMin"],p["globalMax"],"Company staff")]:
        test(a,low and (low>=a or high and high<a),low and low>=a,label+" minimum")
        test(b,high and (high<=b or low and low>b),high and high<=b,label+" maximum")
    on=get("attendance")
    test(p["onsite"],isinstance(on,int),isinstance(on,int) and on>=p["onsite"],"Regular attendance")
    test(p["unknown"]=="Strict" and (p["minimum"] or p["maximum"]),
         staff.get("status")=="Verified",True,"Require verified local count")
    test(p["verified"],local,local,"Operating address")
    test(p["named"],person,person,"Named buyer")
    test(p["roleMatch"],person and buyer.get("role"),role_match,"Professional role")
    test(p["authority"],authority,verified,"Buyer remit for target persona")
    test(p["industries"],sector,sector in p["industries"],"Industry")
    test(p["pattern"]!="Any",get("pattern"),get("pattern")==p["pattern"] or p["pattern"]=="Shift" and get("pattern")=="Night shift","Work pattern")
    test(p["signals"],flags.intersection(p["signals"]),bool(flags.intersection(p["signals"])),"Commercial signal")
    test(p["canteen"]!="Any",meal!="Unknown" or p["canteen"]=="Unknown" or get("provider")=="External provider" and p["canteen"]=="External provider",
         meal==p["canteen"] or p["canteen"]=="External provider" and incumbent and get("provider")=="External provider","Meal coverage")
    test(p["excludeFull"],True,not full,"Confirmed sufficient service")
    test(True,True,score>=p["score"],"Minimum priority")
    test(True,True,pct>=p["coverage"],"Minimum evidence")
    stale=[k for k in f if (k in REQUIRED or f[k].get("operator")) and not 0<=age(f[k])<=(p["freshness"] or 365)]
    test(p["freshness"],not gaps and not stale,not stale,"Refresh sources")
    bucket="Excluded" if no or unknown and p["unknown"]=="Strict" else "Research" if unknown else "Match"
    holds=["Verify "+k for k in gaps]+["Resolve "+k for k in conflicts]+["Refresh "+k for k in stale]
    for ok,reason in [(local,"Workplace identity"),(lo and lo>=50 and staff.get("status")=="Verified","Verified site scale ≥ 50"),
        (on,"Verify regular attendance"),(gap,"Check meal coverage and incumbent service"),(verified,"Confirm authority for "+p["persona"]),
        (clear,"Document internal clearance"),(bucket=="Match","Target criteria unresolved")]:
        if not ok:holds.append(reason)
    restricted=bool(any(r.get(k) for k in ("refused","suppressed","restricted","disqualified","consent_withdrawn")) or r.get("stage") in ("Previous exclusion","Inactive site") or get("restriction") or any(e["field"]=="restriction" for e in events)
                    or get("interest")=="No interest" or any(e["field"]=="interest" and e["value"]=="No interest" for e in events))
    blocked=not local or not portfolio.valid_identity(r["company"]) or not portfolio.valid_identity(get("address")) or (person and not portfolio.valid_identity(person)) or r.get("ambiguous") or r.get("identity_conflict") or full or "buyer" in conflicts or bucket=="Excluded"
    if hi and isinstance(on,int) and on>hi:holds.append("Attendance exceeds local workforce")
    if get("global") and lo and get("global")<lo:holds.append("Local workforce exceeds company count")
    if restricted:holds.insert(0,"Suppression cannot be overridden")
    elif blocked:holds.insert(0,"Check identity, coverage or exclusion")
    status="Suppressed" if restricted else "Blocked" if blocked else "Research required" if holds else "Ready for outreach review"
    return dict(id=str(r["id"]),company=r["company"],address=get("address"),industry=sector,staff=lo,high=hi,meal=meal,
                staffSource=staff.get("status"),available=bool(local),
                buyer=person,role=buyer.get("role"),roleMatch=role_match,signals=sorted(flags),coverage=pct,score=score,components=components,
                raw=base,original=r["score"],oldRank=r["rank"],gaps=gaps,holds=holds,conflicts=conflicts,checks={k:k not in gaps for k in REQUIRED},
                bucket=bucket,reasons=no+unknown,status=status,ready=not holds,opportunity=gap,authority=verified,
                qualified=bool(not new and not holds and get("interest")=="Expressed interest"),verified=len(events))

