"""Prepare a scoped order without opening a grant or connecting to a provider."""
from uuid import UUID, uuid4
from app.research import area_market, lead_permit, store
from tools.targeting import require, stamp
from tools.municipalities import resolve

POLICY="employer-discovery-v1"


def configuration(order,sector):
    p=order["profile"]
    towns=order["area"][1:]
    n=order["target"]
    geo=order["municipality"]
    slots=max(n,2 if order["language"]=="de+en" else 1)
    return lead_permit.Config(city=geo["local"] if geo["disambiguated"] else p["city"],municipalities=towns,scope="municipalities" if towns else "core",
        radius=p["radius"] if p["area"]=="Bounded towns" else 25,
        persona=p["persona"],commercial=True,target=n,pool_limit=10,minimum=p["minimum"],maximum=p["maximum"] or None,
        grant_id=order["id"],provider="tavily",sector=sector,limit=4*slots,locale=order["language"],
        hiring_days=min(180,p["freshness"] or 60),move_days=p["freshness"] or 365,discovery_requests=slots,
        resolution_requests=0)


SECTORS={
    "Technology":("Softwareunternehmen","software company"),
    "Manufacturing":("Industrieunternehmen","manufacturing company"),
    "Logistics":("Logistikunternehmen","logistics company"),
    "Services":("Unternehmensberatung","consulting firm"),
    "Finance":("Finanzdienstleister","financial services"),
    "Healthcare":("Gesundheitsunternehmen","healthcare company"),
    "All":("Unternehmen","company"),
}


def terms(cfg,order):
    """Discover workplaces first. Keep size and buyer constraints in the signed profile."""
    geo=order["municipality"]
    languages=(0,1) if cfg.locale=="de+en" else (int(cfg.locale=="en"),)
    for i in range(cfg.discovery_requests):
        en=languages[i%len(languages)]
        variant=i//len(languages)
        place=cfg.city if en else geo["local"]
        if geo["disambiguated"]:place+=" "+geo["district"]
        if order["profile"]["area"]=="Selected towns" and i==0:
            place+='" OR "'+'" OR "'.join(cfg.municipalities)
        elif cfg.municipalities and variant:
            place=cfg.municipalities[(variant-1)%len(cfg.municipalities)]
        clue=(("Standort","office"),("Kontakt","headquarters"),("Niederlassung","branch"))[variant][en]
        yield f'"{place}" {SECTORS[cfg.sector][en]} {clue}'


def specification(p,cmd,ident):
    city=p["city"]
    n,minutes=cmd["target"],cmd["minutes"]
    require(type(n)==int and 1<=n<=3 and type(minutes)==int and 1<=minutes<=10 and
            "cap" not in cmd and cmd["purpose"] in ("Discovery","Refresh","Missing fields")
            and cmd["language"] in ("de+en","de","en") and not p["practice"],
            "Choose 1–3 companies and 1–10 minutes. Refresh outdated credit settings.")
    require(p["minimum"]>=50 and not (0<p["maximum"]<50),"Set the minimum local staff to at least 50 in Targeting.")
    location=resolve(city)
    require(location["city"]==city,"Confirm the canonical market before review.")
    require(city=="Nuremberg" or p["area"]=="Core city","Only core-city research is prepared here.")
    towns=list(area_market.market(city,p["radius"] if p["area"]=="Bounded towns" else 25)) if p["area"]!="Core city" else []
    if p["area"]=="Selected towns":
        require(p.get("towns") and set(p["towns"])<=set(towns),"Select reviewed towns only.")
        towns=list(p["towns"])
    sectors=[{"Professional services":"Services","Financial services":"Finance"}.get(s,s) for s in p["industries"]] or ["All"]
    require(len(set(sectors))==len(sectors))
    order=dict(id=ident,profile=p,target=n,purpose=cmd["purpose"],language=cmd["language"],minutes=minutes,
               area=[location["local"]]+towns,sectors=sectors,municipality=location)
    queries=[q for sector in sectors for q in terms(configuration(order,sector),order)] if cmd["purpose"]=="Discovery" else []
    # One basic search per planned query, plus two initial evidence checks per employer.
    return dict(order,queries=queries,estimated=len(queries)+2*n if queries else 0)


def plan(ws,p,cmd,count,actor):
    return dict(specification(p,cmd,str(uuid4())),cache=count,operator=actor,at=stamp(),workspace=ws,policy=POLICY)


def matches(cfg,order,seconds,available):
    """The request may narrow the admin grant, never expand it or alter its worker."""
    p=order["profile"]
    sectors=[{"Professional services":"Services","Financial services":"Finance"}.get(s,s) for s in p["industries"]]
    return (not p["practice"] and cfg.city in ("Nuremberg","Leipzig") and cfg.provider=="tavily"
            and cfg.program and cfg.plan and cfg.target==order["target"] and cfg.target in (3,5,10) and cfg.pool_limit<=order["target"]
            and cfg.plan.mode==("discover" if order["purpose"]=="Discovery" else "enrich")
            and cfg.city==p["city"] and cfg.persona==p["persona"] and cfg.minimum==p["minimum"]
            and cfg.maximum==(p["maximum"] or None) and cfg.locale==order["language"]
            and list(cfg.municipalities)==order["area"][1:] and sorted(cfg.plan.sectors)==sorted(sectors)
            and cfg.hiring_days==min(180,p["freshness"] or 60) and cfg.move_days==(p["freshness"] or 365)
            and 0<seconds<=order["minutes"]*60 and cfg.limit<=available and cfg.limit<=order["cap"])


def handoff(session,order,operation,confirmation=None):
    """Inspect or queue an independently sealed program. Never create a grant or run a provider here."""
    from app.research import lead_pilot
    from app.core import Problem
    from datetime import datetime, timezone
    from tools.targeting import key
    ws=UUID(session.workspace)
    run=lead_pilot.selected()
    if not run:
        require(operation=="inspect","No independently selected grant.")
        return None
    with store.tx(ws) as db:
        db.execute("set transaction read only")
        g=lead_permit.get(db,run)
        require(g and g["workspace"]==ws and g.get("controlled"),"Check the sealed worker and operator scope.")
        cfg=lead_permit.Config.model_validate(g["controlled"]["config"])
        require(cfg.program and cfg.city==session.campaign.city and cfg.persona==session.campaign.persona,
                "The selected program belongs to another market or buyer.")
        state=lead_pilot.status(db,session.campaign)
        job=db.execute("""select state,request,extract(epoch from now()-created)::integer elapsed
            from runs where id=%s and workspace=%s""",(run,ws)).fetchone()
        if job:
            require(str(job["request"])==order["id"],"This grant already belongs to another order.")
            counts=db.execute("""select count(*) filter(where unit<>'discover') found,
                    count(*) filter(where state='failed') errors,
                    count(*) filter(where state in ('review','partial')) incomplete
                    from jobs where run=%s""",(run,)).fetchone()
            status=dict(**counts,state=job["state"],elapsed=job["elapsed"],reviewed=state["done"],
                        spent=state["spent"],remaining=state["available"],reserved=state["reserved"])
        elif (state.get("ready") and matches(cfg,order,(g["expires"]-datetime.now(timezone.utc)).total_seconds(),
                                           state.get("available",0)) and lead_permit.allowed(g,cfg,run,ws,"search")):
            status=dict(state="Ready",available=state["available"],ceiling=cfg.limit,expires=g["expires"],
                        token=key([order,session.csrf,session.campaign.revision,str(run),cfg.model_dump(),str(g["expires"])]))
        else:
            status=dict(state="Blocked",reason=state.get("blocker") or "Grant, duration, available credits or scope mismatch.")
    if operation=="inspect":return status
    if operation=="cancel":
        require(job and job["state"] in ("running","queued","paused"))
        store.control(ws,run,"cancel")
    elif operation=="authorize":
        require(not job and status["state"]=="Ready" and confirmation==status["token"],
                "Review the exact current worker order first.")
        lead_permit.launch(ws,session.campaign,cfg,UUID(order["id"]))
    else:
        raise Problem(403,"operation","Unsupported operation.")
    return status

