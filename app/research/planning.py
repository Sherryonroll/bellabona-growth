"""Read-only employer plans. A plan confers no provider or budget authority."""
import re
from .discovery import cities
from .provider import destination
from .evidence import HOSTILE

TOPICS={
    "identity":("Employer identity","Impressum Firmensitz Unternehmensprofil","legal notice corporate profile"),
    "address":("Local workplace","Unternehmensstandort Niederlassung Kontakt Anschrift","branch office site address"),
    "local":("Workforce & attendance","Mitarbeiter am Standort Beschäftigte Niederlassung","employees at the site local workforce"),
    "lunch":("Lunch coverage","Kantine Betriebsrestaurant Mitarbeiterrestaurant","staff canteen employee restaurant"),
    "benefits":("Benefits & funding","Essenszuschuss Essensgutscheine Mitarbeiter Benefits","employee benefits lunch allowance meal vouchers"),
    "buyer":("Relevant buyer","Büroleitung Office Manager Workplace Manager","Office Manager Workplace Manager"),
    "hiring":("Active recruitment","Stellenangebote Office Management Personalreferent","current vacancies office management HR"),
    "move":("Office changes","Büroeröffnung Standorterweiterung Umzug","office opening relocation workplace expansion")}
ROLES={
    "Office Manager":("Büroleitung Office Manager Office Management","Office Manager Workplace Manager"),
    "Workplace Manager":("Workplace Manager Facility Management Standortleitung","Workplace Manager Facility Manager"),
    "Procurement":("Einkaufsleitung Beschaffung Procurement","Procurement Manager Head of Procurement"),
    "HR / People and Culture":("Personalleitung Personalreferent HR Manager","Head of People HR Manager People and Culture"),
    "Finance / CFO":("Finanzleitung Mitarbeiterleistungen","Head of Finance employee benefits"),
    "Managing Director":("Standortleitung Geschäftsführung","Site Manager Managing Director")}


def queries(p,cfg,field):
    domain=p["domain"]
    name=" ".join(re.sub(r"[^\w .&+äöüÄÖÜß-]"," ",p["name"]).split())[:86]
    if not name or HOSTILE.search(name) or destination("https://"+domain+"/")!=domain:
        return []
    entries=[]
    for lang in (["en"] if cfg.locale=="en" else ["de"] if cfg.locale=="de" else ["de","en"]):
        en=lang=="en"
        city=cfg.city if en else next(iter(cities(cfg.city)[1:]),cfg.city)
        target=f'"{name}" "{city}"'
        scope=f"site:{domain} "
        phrases=[TOPICS[field][1+int(en)]]
        if field=="buyer":
            phrases=[ROLES[cfg.persona][int(en)],
                     "Head of People People and Culture Employee Experience HR Manager" if en else
                     "Personalleitung Head of People HR Manager Personalreferent",
                     "Facility Management Procurement Workplace Manager" if en else
                     "Standortleitung Facility Management Einkauf Workplace Manager",
                     "Employee Experience People and Culture speaker biography interview" if en else
                     "Employee Experience People and Culture Referent Interview Fachkonferenz",
                     "Office Manager public team announcement" if en else "Büroleitung Office Manager Team Pressemitteilung"]
        if field=="local":
            if p["capacity"]:
                phrases.insert(0,"headquarters employee headcount people" if en else "Hauptverwaltung Zentrale Anzahl Mitarbeiter Personen")
            elif p["staff"]["level"]=="C":
                phrases.insert(0,"latest site employee number environmental report" if en else
                               "aktueller Standortbericht Anzahl Mitarbeiter Umwelterklärung")
            if p["staff"]["level"] in ("A","B","D") and p["staff"].get("minimum"):
                phrases=[]
            phrases.append("hybrid working on-site attendance weekdays" if en else "hybrides Arbeiten Präsenztage Büro Anwesenheit")
        if field=="lunch":
            phrases.append("lunch provider opening hours weekdays partial coverage" if en else
                           "Mittagessen Catering Anbieter Öffnungszeiten Wochentage Teilversorgung")
            if "Internal canteen" in p["lunch"]:
                phrases.reverse()
        if field=="benefits":
            phrases.append("subsidized meals delivered lunch" if en else "Mittagessenzuschuss bezuschusstes Mittagessen Lieferdienst")
        if field=="address" and p["branches"]:
            phrases.insert(0,"separate offices operating entity" if en else "Standortübersicht Betriebsgesellschaft Werke")
        if field=="local" and re.search("manufactur|industrial|production",p.get("industry") or "",re.I):
            phrases.insert(0,"plant employees shifts" if en else "Werk Mitarbeiter Schichtbetrieb")
        for i,words in enumerate(phrases):
            official=field!="identity" and (i==0 or field!="buyer" and field!="local")
            q=(scope if official else "")+words+" "+target
            entries.append(dict(language=lang,query=q,source="Official domain" if official else "Public sources · verify independently"))
    return entries


def validation_queries(p,cfg,kind):
    """Supervised G1 alternatives. Group adjacent gaps for shared extraction."""
    factory=kind in ("print","plant")
    local={
        "hq":"Zentrale Anschrift Mitarbeiter am Standort Personen Geschäftsbericht 2025",
        "office":"Mitarbeiter am Standort Firmensitz Beschäftigte weitere Standorte",
        "print":"Druckzentrum GmbH Anschrift Mitarbeiter Standort Schichtbetrieb Umwelterklärung 2025",
        "plant":"Werk Mitarbeiter Standort Anschrift Schichtbetrieb Beschäftigte 2026"
    }[kind]
    groups=[
        [("local",local,True),
         ("lunch","Betriebsrestaurant Kantine Mitarbeiterrestaurant Catering Mittagessen",False)],
        [("benefits","Benefits Essenszuschuss Mittagessen Arbeitgeberleistungen Gesundheit",False),
         ("buyer","Personalleitung Head of HR Personalreferent Facility Management Standortleitung",False)],
        [("hiring","aktuelle Stellenangebote Karriere offene Stellen 2026",True),
         ("move","Standorterweiterung Produktion Investition Umzug 2026" if factory else
          "Büro Erweiterung Umzug New Work Präsenzpflicht 2026",False)]]
    if not factory:
        groups[0].append(("local","mobiles Arbeiten hybrides Arbeiten Präsenztage Büro Anwesenheit",False))
        groups[1].append(("buyer","Office Manager People Culture Employee Experience Workplace Management",False))
        groups=[groups[0]+groups[1][:1],groups[1][1:]+groups[2]]
    else:
        groups=[groups[0]+groups[1][:1],groups[1][1:]+groups[2]]
    for group in groups:
        result=[]
        for field,words,official in group:
            options=queries(p,cfg,field)
            if not options or options[0]["language"]!="de":
                raise ValueError("Missing validation subject")
            target=options[0]["query"].split('"',1)[1]
            query=(f'site:{p["domain"]} ' if official else "")+f'"{target} '+words
            result.append((field,query))
        yield result


def priority(p,row):
    factors=[]
    def add(condition,n,label):
        if condition:
            factors.append(dict(points=n,reason=label))
    staff=p["staff"]
    scale=staff["estimate"] or staff["minimum"] or 0
    add(p["site"],20,"One supported local workplace")
    if not p["site"]:
        if p["branches"]:
            add(True,10,"Distinct local addresses need separation")
        elif staff["level"]=="C" and (staff["source"] or {}).get("site_evidence"):
            add(True,12,"First-party report identifies a specific site")
    if staff["level"] in ("A","B","D") and scale>=50:
        add(True,30,"Current local scale evidence")
    elif staff["level"]=="C" and scale>=50:
        add(True,24,"Historical site scale warrants a fresh count")
    elif p["capacity"] and (p["capacity"].get("quantity") or 0)>=50:
        add(True,21,"Substantial workload or capacity clue, people unknown")
    elif any(c["type"]=="historical external clue" for c in p["indicators"]):
        add(True,8,"Dated secondary site clue needs first-party confirmation")
    elif any(c["type"]=="multiple sites" for c in p["indicators"]):
        add(True,4,"Multi-site total needs allocation")
    add(p["resolved"],10,"Matched official domain")
    add(p["groups"].get("legal"),5,"Supported legal identity")
    add(p["capacity"].get("scope")=="headquarters",10,"Headquarters disclosure")
    add(re.search("software|finance|professional|media|technology",p["industry"] or "",re.I),8,"Office-intensive activity")
    add(any(destination(page["url"])==p["domain"] or destination(page["url"]).endswith("."+p["domain"])
            for page in row["document"]["pages"]),7,"First-party documents retained")
    add(p["groups"].get("funding") or any(c["value"] in ("Meal vouchers","Meal subsidy") for c in p["meals"]),5,"Benefits evidence")
    add("move" in p["signals"],5,"Recent office change")
    return factors


def plan(p,row,cfg,limit=8):
    """Dry run. One basic search and one optional extract per selected gap."""
    groups=p["groups"]
    factors=priority(p,row)
    score=sum(x["points"] for x in factors)
    known_staff=p["staff"]["level"] in ("A","B","D")
    meals={c["value"] for c in p["meals"]}
    known={
        "identity":p["resolved"] and bool(groups.get("legal")),
        "address":p["site"],
        "local":known_staff and bool(groups.get("presence")),
        "lunch":bool(meals & {"Internal canteen","No internal canteen","Adequate service","Partial coverage","External provider"}),
        "benefits":bool(groups.get("funding") or meals & {"Meal subsidy","Meal vouchers"}),
        "buyer":bool(p["buyer"]),
        "hiring":"hiring" in p["signals"],"move":"move" in p["signals"]}
    staff=p["staff"]
    clue=staff["confidence"]+" · "+(staff["original"] or "No site count")
    if p["capacity"]:
        clue+=" · "+p["capacity"]["value"]+" (not people)"
    observations={
        "identity":p["name"]+" · "+("domain matched" if p["resolved"] else "check entity"),
        "address":p["address"].get("value") or ("Multiple sites" if p["branches"] else "No single workplace verified"),
        "local":clue+(" · "+groups["presence"][0]["value"] if groups.get("presence") else " · Attendance unknown"),
        "lunch":p["lunch"],
        "benefits":", ".join(sorted(meals & {"Meal subsidy","Meal vouchers"})) or
            ("Funded benefit" if groups.get("funding") else "Local subsidy unknown"),
        "buyer":p["buyer"].get("role") or ("Professional clue only" if p["contacts"] else "No verified relevant role"),
        "move":p["signals"].get("move",{}).get("value","No verified recent change"),
        "hiring":p["signals"].get("hiring",{}).get("value","No verified active vacancy")}
    why={
        "identity":"Verify the operating entity before attributing group evidence.",
        "address":"Separate the workplaces before assigning staff." if p["branches"] else "Confirm street, postcode and local operating entity.",
        "local":"Check recurring attendance and weekdays." if known_staff else
            "Confirm current people at this site. Never convert FTE or seats." if p["capacity"] else
            "Refresh the dated site count." if staff["level"]=="C" else "Get an employer-specific site count and attendance basis.",
        "lunch":"Establish the provider and coverage by weekday. Silence proves nothing.",
        "benefits":"Check whether meal funding extends to workplace delivery.",
        "buyer":"Verify a current local "+cfg.persona+" or department lead. Confirm purchasing remit separately.",
        "hiring":"Check a dated open vacancy for this workplace.",
        "move":"Find the event date independently of publication."}
    attempted=set(row["document"].get("attempted_fields",[]))
    order=dict(identity=90 if not p["resolved"] else 65,address=85,local=80,lunch=75,buyer=70,benefits=55,hiring=45,move=40)
    if p["capacity"] or staff["level"]=="C" or any(c["type"]=="historical external clue" for c in p["indicators"]):
        order["local"]=88
    if "move" in p["signals"]:
        order["lunch"]=84
    if p["lunch_scope"] in ("Employer only","Group or entity unresolved"):
        why["lunch"]="Check whether the employer's provision applies to the selected workplace."
    if p["branches"]:
        order["address"]=95
    if staff["level"]=="C":
        why["local"]="Refresh the dated site count for "+(staff["source"].get("site_evidence") or p["name"])+"."
    if known["lunch"] and "Internal canteen" in meals and not meals & {"Partial coverage","Dissatisfaction","Replacement sought","Adequate service"}:
        known["lunch"]=False
        why["lunch"]="Check whether the existing canteen covers satellite offices and every workday."
    if row["document"].get("briefing",{}).get("hold"):
        hold=row["document"]["briefing"]["hold"]
    elif p["tier"]=="Excluded":
        hold=p["next"]
    elif ("Internal canteen" in p["lunch"] and not meals & {
            "Partial coverage","Dissatisfaction","Replacement sought","No internal canteen"}):
        hold="Existing canteen evidence. Defer spend pending a specific coverage gap."
    elif any(c["field"]=="group_catering" for c in p.get("observations",[])) and not meals:
        hold="Group catering clue. Check local coverage offline before spending."
    elif p["eligible"] and p["buyer"]:
        hold="Eligible with a candidate. Review evidence before further spend."
    elif row.get("ambiguous") or not p["resolved"]:
        hold="Review identity or group ownership before targeted research."
    elif any(0<(c.get("approximate") or 0)<cfg.minimum for c in row["document"]["claims"]
             if c["field"]=="company_staff" and c["source"]=="extract" and c.get("decision")!="reject"):
        hold="Small company-wide estimate. Verify scale offline before paid research."
    elif not score:
        hold="No reliable workplace or employer clue yet."
    else:
        hold=""
    budget=max(0,min(limit,8 if score>=45 else 4 if score>=25 else 2))
    actions=[]
    for field in sorted(order,key=lambda k:-order[k]):
        options=[] if known[field] else queries(p,cfg,field)
        history=field in attempted
        if history:
            options=[q for q in options if q["query"] not in row["document"].get("planned_queries",[])]
        status="Supported" if known[field] else "Attempted · unresolved" if history else "No targeted pass recorded"
        maximum=2 if options and budget>=2 and not hold else 0
        budget-=maximum
        actions.append(dict(category=field,label=TOPICS[field][0],status=status,known=observations[field],
            reason=why[field],importance=order[field],options=options,maximum=maximum))
    first=next((x for x in actions if x["maximum"]),None)
    return dict(version="G1",mode="Dry run",priority=score,factors=factors,hold=hold,
                assessment="Verified exclusion" if p["tier"]=="Excluded" else
                "Evidence-backed fit" if p["eligible"] else "Insufficient evidence",
                maximum=sum(a["maximum"] for a in actions),categories=actions,
                next=first["reason"] if first else hold or "No additional automatic search proposed.",
                query=first["options"][0]["query"] if first else None)
