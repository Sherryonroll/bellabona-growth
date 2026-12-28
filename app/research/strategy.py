"""Versioned query vocabulary and employer resolution. No page controls where we connect."""
import re


TOPICS={
 "address":("Impressum Kontakt Anfahrt Anschrift Niederlassung","address branch office imprint"),
 "local":("Mitarbeiter Mitarbeitende Beschäftigte Mitarbeiterinnen und Mitarbeiter Kolleginnen und Kollegen Belegschaft am Standort Niederlassung Arbeitsplätze Büroräume Bürofläche Standort Erweiterung",
          "employees working at the office headcount local team workplace expansion"),
 "buyer":("Personalleitung Leiter Personal Personalabteilung HR Director Head of People People and Culture Office Management Büroleitung Standortleitung Facility Management Workplace Management Geschäftsführung Einkaufsleitung",
          "team office management facilities HR director procurement leadership"),
 "lunch":("Kantine Betriebskantine Betriebsrestaurant Mitarbeiterrestaurant Essenszuschuss Mittagessenzuschuss Mitarbeiterverpflegung Betriebsgastronomie Verpflegung Mittagessen Catering Essensgutscheine",
          "staff canteen cafeteria meal vouchers lunch subsidy employee benefits"),
 "hiring":('Wir suchen Stellenangebote Offene Stellen Office Management HR','hiring office manager HR vacancies'),
 "move":("Neue Büroräume Neue Niederlassung Standorteröffnung Neuer Standort Standortwechsel Umzug Standorterweiterung Neue Arbeitsplätze",
         "new office opening relocation expansion workplace investment")
}
SIGNAL=re.compile(r"(?i)umzug|umgezogen|verlegt|neue.{1,12}büro|eröffnet|standortwechsel|expand|relocat|open.{1,18}office|office manager|personalreferent|HR director|stellenangebot|bewerben|hiring|workplace|benefit|return to office|arbeitsplätze")
ORGANIZATION=re.compile(r"\b(?:[A-ZÄÖÜ][\w&.+-]{1,34}\s+){1,4}(?:GmbH(?: & Co\. KG)?|AG|SE|KG|UG)\b")


def market_queries(cfg):
    from .screening import plan
    for _,query in plan(cfg,rounds=5):
        yield query


def field_query(field,profile,cfg,index=0):
    from .discovery import cities
    english=cfg.locale=="en" or (cfg.locale=="de+en" and index%2==1)
    city=cfg.city if english else next(iter(cities(cfg.city)[1:]),cfg.city)
    topic=TOPICS[field][int(english)]
    if not english:
        # Keep a focused phrase group per request. Rotate through the full vocabulary on later passes.
        phrases={"local":('"am Standort" Mitarbeiter Mitarbeitende Beschäftigte Belegschaft','Niederlassung Kolleginnen und Kollegen Mitarbeiterinnen und Mitarbeiter','Standort Erweiterung Arbeitsplätze Büroräume Bürofläche'),
                 "buyer":('Personalleitung Standortleitung Büroleitung Head of People','Leiter Personal Personalabteilung HR Director People and Culture','Office Management Facility Management Workplace Management Geschäftsführung Einkaufsleitung'),
                 "lunch":('Kantine Betriebsrestaurant Mitarbeiterrestaurant Essenszuschuss','Betriebskantine Mittagessenzuschuss Mitarbeiterverpflegung Betriebsgastronomie','Verpflegung Mittagessen Catering Essensgutscheine'),
                 "move":('Neue Büroräume Umzug Standorterweiterung','Neue Niederlassung Standorteröffnung Neuer Standort Standortwechsel Neue Arbeitsplätze')}
        choices=phrases.get(field,(topic,))
        topic=choices[(index//2)%len(choices)]
    if field=="buyer":
        departments={
          "Office Manager":("Büroleitung Office Manager Standortleitung Workplace Experience","Office Manager workplace experience site manager"),
          "Workplace Manager":("Leitung Facility Management Workplace Manager Büroleitung","Facilities Manager Workplace Manager Office Management"),
          "HR / People and Culture":("Personalleitung Leitung Personal Personalreferent HR Business Partner Head of People People Operations","HR Business Partner People and Culture Head of People"),
          "Procurement":("Einkaufsleitung Leiter Einkauf Beschaffung","Head of Procurement Purchasing Manager"),
          "Finance / CFO":("Leitung Finanzen Finanzleitung CFO","Finance Director CFO"),
          "Managing Director":("Geschäftsführung Standortleitung","Managing Director site manager")}
        topic=departments[cfg.persona][int(english)]
    sector=profile.get("sector","") if field=="local" else ""
    if field=="local" and not sector:
        from .evidence import INDUSTRIES as sectors
        seed=" ".join(r["title"]+" "+r["text"] for r in profile.get("seeds",[]))
        sector=next((k for k,pattern in sectors.items() if re.search(pattern,seed,re.I)),"")
    persona=cfg.persona if field=="buyer" else ""
    return " ".join(f'site:{profile["id"]} "{city}" {sector} {topic} {persona}'.split())[:375]


def screen(rows,cfg):
    """Retain every document, including the subjects from third-party evidence."""
    from . import subjects,events
    from .discovery import candidates,geography
    from .sources import root
    report=[]
    for row in rows:
        meta=subjects.inspect(row,cfg)
        text=row["title"]+" • "+row["text"]
        signal=SIGNAL.search(text)
        record=dict(url=row["url"],origin="event" if signal else "company",title=row["title"],
            event=signal[0] if signal else None,retrieved=row["retrieved"],publisher=root(row["url"]),
            channel=row.get("channel","unclassified"),published=row.get("published"),excerpt=row["text"][:300],
            clues=events.clues(row,cfg,meta),reason="No supported local employer relationship",**meta)
        if geography(text,cfg)=="outside":
            record["reason"]="Outside target geography. Distance not verified"
        elif record["subjects"]:
            record["reason"]="Employer identified separately. Verify domain."
        report.append(record)
    valid=[]
    for profile in candidates(rows,cfg):
        if profile["ambiguous"]:
            continue
        direct=[row for row,a in zip(rows,report) if row in profile["seeds"] and subjects.official(row,a,profile)]
        if direct:
            profile["seeds"]=direct
            profile["domain_basis"]=direct[0]["url"]
            valid.append(profile)
            for row,a in zip(rows,report):
                if row in direct:
                    a.update(employer=profile["id"],reason="Employer and first-party document match")
                    if a["document_type"]=="Unknown":
                        a["document_type"]="Official company page"
    return valid,report


def resolve(rows,cfg,job,provider,limit=2):
    from . import subjects
    from .sources import root
    from .discovery import geography,legal_names,cities
    from .evidence import HOSTILE
    from .screening import prequalify
    options,audit=screen(rows,cfg)
    resolved={p["id"]:p for p in options}
    groups={}
    for i,a in enumerate(audit):
        for s in a["subjects"]:
            if s["status"]=="Provisional":
                groups.setdefault(subjects.key(s["name"]),[]).append((i,s))
    def rank(group):
        return min({"workforce":0,"workplace":0,"tenant":1,"move":1,"hiring":2,"employer":2}.get(s["relation"],3)
                   for _,s in group)
    # A first-party imprint may itself be the only subject. Check competing
    # legal domains even when the candidate generator deduplicated the name.
    for p in options:
        group_key=subjects.key(p["name"])
        if group_key not in groups and p["legal"]:
            for index,a in enumerate(audit):
                if a.get("employer")==p["id"]:
                    item=dict(name=p["name"],relation="identity",excerpt=p["name"],
                              publisher=p["id"],url=a["url"],status="Provisional",domain=None)
                    a["subjects"].append(item)
                    groups[group_key]=[(index,item)]
                    break
    calls=0
    for group in sorted(groups.values(),key=rank):
        name=group[0][1]["name"]
        def match(batch):
            links={}
            for r in batch:
                if HOSTILE.search(r["title"]+" • "+r["text"]):
                    continue
                if subjects.association(name,r):
                    links.setdefault(root(r["url"]),[]).append(r)
            return links
        possible=match(rows)
        for p in resolved.values():
            if subjects.key(p["name"])==subjects.key(name):
                possible.setdefault(p["id"],p["seeds"])
        extra=[]
        if not possible and provider and calls<limit and len(resolved)<cfg.target:
            calls+=1
            city=cfg.city if cfg.locale=="en" else next(iter(cities(cfg.city)[1:]),cfg.city)
            extra=provider.request(job,"search",{"query":f'"{name}" "{city}" Impressum Standort'})
            for i,s in group:
                s["lookup"]=calls
            possible=match(extra)
            direct,_=screen(extra,cfg)
            for p in direct:
                if subjects.key(p["name"])==subjects.key(name):
                    possible.setdefault(p["id"],p["seeds"])
        if len(possible)>1:
            # Resolve mirrors only if matching legal imprints independently declare
            # one of the already verified domains. Never follow a document's address.
            declared=[]
            for host,anchors in possible.items():
                listed={v.lower() for r in anchors for v in re.findall(
                    r"(?i)\b(?:Internet|Website)\s*:\s*(?:https?://)?(?:www\.)?([a-z0-9.-]+\.[a-z]+)(?=[/\s]|$)",r["text"])}
                if len(listed)==1:
                    declared.extend(listed)
            if len(declared)==len(possible) and len(set(declared))==1 and declared[0] in possible:
                possible={declared[0]:possible[declared[0]]}
        if len(possible)>1:
            for domain in possible:
                if domain in resolved and subjects.key(resolved[domain]["name"])==subjects.key(name):
                    del resolved[domain]
        if len(possible)!=1:
            if possible:
                for _,s in group:
                    s.update(status="Review",reason="Competing corporate domains")
            continue
        domain,anchors=next(iter(possible.items()))
        for alt in list(resolved):
            if alt!=domain and subjects.key(resolved[alt]["name"])==subjects.key(name):
                del resolved[alt]
        chosen=resolved.get(domain)
        if chosen and subjects.key(chosen["name"])!=subjects.key(name):
            for _,s in group:
                s.update(status="Review",reason="Competing entities on one domain")
            continue
        if not chosen:
            seeds=[r for r in rows+extra if root(r["url"])==domain and
                   (r in anchors or geography(r["text"]+" "+r["title"],cfg)=="city")
                   and subjects.inspect(r,cfg)["document_type"]!="Quarantined"]
            names=[n for r in anchors for n in legal_names(r["title"]+" • "+r["text"],domain) if subjects.key(n)==subjects.key(name)]
            legal=next(iter(names),None)
            chosen=dict(id=domain,name=legal or name,legal=legal,aliases=list(dict.fromkeys(names)),
                        seeds=seeds,ambiguous=False,domain_basis=anchors[0]["url"])
            resolved[domain]=chosen
        for i,s in group:
            s.update(domain=domain,status="Linked",domain_basis=chosen["domain_basis"],reason="Independent company match")
            a=audit[i]
            a.setdefault("matched_domains",[]).append(domain)
            if len(a["subjects"])==1:
                a.update(employer=domain,reason="Employer resolved separately")
            if a["publisher"]!=domain:
                chosen.setdefault("origins",[]).append(rows[i] if len(a["subjects"])==1 else
                                                        dict(rows[i],resolved_subject=s["name"]))
    for p in resolved.values():
        p.update(prequalify(p,p["seeds"]+p.get("origins",[]),cfg))
    pool=[p for p in resolved.values() if p["ceiling"]]
    if cfg.commercial:
        from .commercial_sources import prioritize
        retained=prioritize(pool,job,cfg)[:cfg.target]
    else:
        retained=sorted(pool,key=lambda p:p["priority"]!="Priority")[:cfg.target]
    selected={p["id"] for p in retained}
    for item in audit:
        candidate=resolved.get(item.get("employer"))
        if candidate:
            item.update(priority=candidate["priority"],indicators=candidate["indicators"])
        if candidate and not candidate["ceiling"]:
            item.update(outcome=candidate["priority"],reason=candidate["priority_reason"])
        elif item.get("employer") in selected:
            item["outcome"]="Retained"
        elif candidate:
            item.update(outcome="Deferred",reason="Candidate limit reached")
        else:
            item["outcome"]="Linked" if item.get("matched_domains") else (
                "Unresolved" if item.get("subjects") else "Rejected")
    return retained,audit


def priorities(profile,rows,cfg):
    from .evidence import extract
    claims=[c for r in rows for c in extract(profile,r,cfg)]
    supported={c["field"] for c in claims if c["status"]=="supported"}
    pending=[f for f in ("address","local","buyer","lunch","hiring","move") if f not in supported]
    if any(c.get("strong") and c.get("relevant") and c["source"]=="extract" for c in claims) and "buyer" in pending:
        pending.remove("buyer")
    if profile.get("indicators",{}).get("office_clue") and "local" in pending:
        pending.remove("local")
        pending.insert(0,"local")
    if "local" not in pending and not any(c["field"]=="local" and c["status"]=="supported"
            and (c.get("lower") or 0)>=cfg.minimum for c in claims):
        pending.insert(0,"local")
    return pending
