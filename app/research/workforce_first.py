"""Supervised one-ticket orders. Every dispatch requires fresh account and ledger checks."""
import json
import re
from . import store
from .discovery import cities, norm
from .provider import Gap, destination
from .pilot import available

FLOOR=735


def plan(cfg):
    names=cities(cfg.city)
    city=names[1] if len(names)>1 else cfg.city
    return dict(directory=f'site:keytobavaria.de/firmendetails/ "{city}" "Beschäftigte (Standort)" {max(cfg.minimum,100)} Mitarbeiter',
        technology=f'site:keytobavaria.de/firmendetails/ "PLZ / Ort" "{city}" "Beschäftigte (Standort)" Software Informationstechnologie {cfg.minimum}',
        engineering=f'site:keytobavaria.de/firmendetails/ "{city}" "Beschäftigte (Standort)" Maschinenbau Elektrotechnik Produktion {max(cfg.minimum,100)}',
        ranking=f'{city} größte Arbeitgeber Tabelle "in {city}" Mitarbeiter am Standort Unternehmen Beschäftigte Stand 2025 2026',
        environment=f'filetype:pdf "Standort {city}" Umwelterklärung Mitarbeiterzahl Beschäftigte am Standort Werk Mitarbeiter 2025',
        sustainability=f'filetype:pdf Nachhaltigkeitsbericht "am Standort {city}" Mitarbeiter Beschäftigte Anzahl Standorte 2025',
        economic=f'site:nuernberg.de Wirtschaftsförderung "{city}" Unternehmen "am Standort" Beschäftigte Mitarbeiter Firmenzentrale' if cfg.city=="Nuremberg" else f'{city} Wirtschaftsförderung Beschäftigte Unternehmen am Standort',
        plant=f'"am Standort {city}" "Mitarbeiter" Werk Hauptsitz Produktion Unternehmen rund Beschäftigte',
        office=f'"in unserer {city}er Zentrale" Mitarbeitende Hauptverwaltung Büro {cfg.minimum} Beschäftigte')


def observations(page,cfg):
    """Automatic candidates only. Preserve the passage for supervised attribution."""
    local="|".join(re.escape(s) for s in cities(cfg.city))
    labels=r"(?:Mitarbeiter(?:innen)?|Beschäftigte[nr]?|Mitarbeitende[nr]?|employees)"
    numbers=r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+|\d{1,6})(?![\d.,]\d)"
    pattern=rf"{numbers}\s*{labels}\b"
    for m in re.finditer(pattern,page["text"],re.I):
        text=page["text"]
        start=max(0,m.start()-135)
        excerpt=text[start:m.end()+95]
        n=int(m[1].replace(".",""))
        if not n or 1990<=n<=2030:
            continue
        location=bool(re.search(rf"\b(?:{local})\b",excerpt,re.I))
        single=bool(re.search(rf"\b(?:Standort|Werk|Zentrale|Büro)\s+(?:in\s+)?(?:{local})\b",excerpt,re.I))
        if re.search(r"weltweit|insgesamt|mehreren|Standorten|FTE|VZK|geplant|Kunden|bis zu|konzern",excerpt,re.I):
            single=False
        yield dict(number=n,city_mention=location,site_hint=single,excerpt=excerpt,url=page["url"],
                   title=page["title"],preferred=single and n>=cfg.minimum)


def ledger(db):
    g=db.execute("select * from workforce_gate").fetchone()
    n=len(g["requests"])
    r=db.execute("""select b.reserved,b.ceiling,p.reserved first,p.closed one,v.reserved second_count,
        v.closed two,m.reserved third_count,m.closed three,f.closed four,jsonb_array_length(f.requests) fourth_count,
        (select count(*) from usage) tickets,(select sum(measured) from usage) measured,
        (select sum(measured) from usage where run<>%s) prior,
        (select count(*) from usage where run=%s and (status<>'ok' or measured is null)) problems
        from budget b cross join pilot p cross join validation v cross join market m cross join focus f""",
        (g["run"],g["run"])).fetchone()
    if (tuple(r[k] for k in ("reserved","ceiling","first","one","second_count","two","third_count","three",
                            "four","fourth_count","prior"))!=(146,146,14,True,36,True,20,True,True,15,202)
            or r["tickets"]!=231+n or n>g["ceiling"] or r["measured"]>202+n):
        raise Gap("Unexpected cumulative ledger")
    return g,r


def reconcile(db,report):
    gate,r=ledger(db)
    left=available(report,r["tickets"],r["measured"])
    print("Free plan",report["account"]["plan_limit"],"paygo",report["account"]["paygo_usage"],
          "account",report["account"]["plan_usage"],"key",report["key"]["usage"],"key limit",report["key"]["limit"],
          "balance",left,"tickets",r["tickets"],"reported",r["measured"],"closed",gate["closed"],flush=True)
    return left


def permit(provider,job):
    from .pilot import probe
    if (not provider.metered or provider.pilot_run!=job["run"] or not job["config"]["commercial"]
            or probe(provider)<=FLOOR):
        raise Gap("Protected free balance or incorrect session")


def check(g,pos):
    if (not g or g["closed"] or pos!=len(g["requests"]) or not 0<=pos<min(30,g["ceiling"])
            or len(g["assessment"])!=150):
        raise Gap("Stale, closed or exhausted checkpoint")


def ticket(db,job,endpoint,digest):
    g=db.execute("select * from workforce_gate where run=%s for update",(job["run"],)).fetchone()
    check(g,job["position"])
    if job["unit"]!="workforce-"+str(job["position"]) or ledger(db)[1]["problems"]:
        raise Gap("Invalid lease or unresolved dispatch")
    record=dict(job["dispatch"],digest=digest,endpoint=endpoint)
    db.execute("update workforce_gate set requests=requests||%s where run=%s",(store.Jsonb([record]),job["run"]))


def pages(db,g):
    data=db.execute("select digest,response from usage where run=%s order by id",(g["run"],)).fetchall()
    result=[]
    for action,t in zip(g["requests"],data,strict=True):
        if t["digest"]!=action["digest"]:
            raise Gap("Unexpected ticket sequence")
        result.extend(t["response"] or [])
    return result


def order(g,choice,cfg,rows):
    intents=plan(cfg)
    previous=g["requests"]
    if not previous and choice!="directory":
        raise Gap("Start with employment directories")
    if previous and g["ceiling"]==2 and not isinstance(choice,list):
        raise Gap("Only conditional extraction allowed before checkpoint A")
    if isinstance(choice,dict) and set(choice)=={"verify"} and g["ceiling"]>=15:
        index=choice["verify"]
        if type(index)!=int or not 0<=index<len(rows):
            raise Gap("Invalid source position")
        row=rows[index]
        # Never turn retrieved text into a destination. Only use a bounded legal name as data.
        name=row["text"].split(" ##")[0].removeprefix("# ")
        if (destination(row["url"])!="keytobavaria.de" or not re.fullmatch(r"[\wÄÖÜäöüß .()&-]{2,64} (?:GmbH|AG|SE|KG)",name)
                or not any(re.search(r"\b\d{5}\s+"+re.escape(city)+r"\b",s["text"],re.I)
                           for s in rows if s["url"]==row["url"] for city in cities(cfg.city))
                or not any(int(n)>=cfg.minimum for n in re.findall(r"\b(\d{2,5}) Beschäftigte \(Standort\)",row["text"]))):
            raise Gap("Named site-scale evidence required")
        intents["verify"]=f'"{name}" {cfg.city} Impressum Standort Mitarbeiter Team Personal Karriere'
        choice="verify"
    if isinstance(choice,str) and choice in intents:
        query=intents[choice]
        if all(a.get("query")!=query for a in previous):
            return dict(query=query)
    if isinstance(choice,list) and 1<=len(choice)<=5 and all(type(i)==int and 0<=i<len(rows) for i in choice):
        urls=[rows[i]["url"] for i in choice]
        used={url for a in previous for url in a.get("urls",[])}
        if (len(set(urls))==len(urls) and not used.intersection(urls) and all(map(destination,urls))
                and all(rows[i]["source"]=="search" for i in choice)):
            return dict(urls=urls)
    raise Gap("Use a new approved intent or retained search positions")


def advance(g,rows,checks):
    """Reviewed exact passages only. Checkpoints never infer current scale from a city total."""
    n=len(g["requests"])
    stage=g["ceiling"]
    if g["closed"] or stage==30 or not (n==stage or stage==2 and n==1):
        raise Gap("No checkpoint pending")
    seen=set()
    from .subjects import key
    known={key(r["name"]) for r in g["assessment"]}
    for c in checks:
        page=rows[c["index"]]
        name=key(c["employer"])
        quote=c["quote"]
        if (not name or name in known or name in seen or not c.get("reviewed_site") or
                not c.get("new_observation") or not c.get("verification_path") or
                c["employer"] not in page["text"] or not quote or len(quote)>650 or quote not in page["text"]
                or not re.search(r"Nürnberg|Nuremberg",page["text"],re.I)
                or not re.search(r"Standort|Werk\b|Hauptsitz|Zentrale|Büro|site\b",quote,re.I)
                or not re.search(r"Mitarbeit|Beschäftigt|employees",quote,re.I)
                or not re.search(r"(?<!\d)"+re.escape(c["quantity"])+r"(?!\d)",quote)
                or int(c["quantity"].replace(".","").replace(" ",""))<50
                or not re.search(r"(?<!\d)"+re.escape(c["quantity"])+r"\s+(?:Mitarbeiter|Beschäftigte|employees)",quote,re.I)
                or not any(p["url"]==page["url"] and re.search(r"\b\d{5}\s+(?:Nürnberg|Nuremberg)\b",p["text"],re.I)
                           for p in rows)):
            raise Gap("Check attribution, duplication, scale and verification path")
        seen.add(name)
    if stage==2 and len(seen)<2:
        return n+4
    if not seen or stage==15 and len(seen)<2:
        raise Gap("Insufficient evidence to continue")
    return 30 if stage==15 else 15


def checkpoint(run,checks,reason):
    with store.tx(worker=True) as db:
        g=db.execute("select * from workforce_gate where run=%s for update",(run,)).fetchone()
        if not g or not reason.strip() or ledger(db)[1]["problems"]:
            raise Gap("Review required")
        ceiling=advance(g,pages(db,g),checks)
        record=dict(at=len(g["requests"]),reason=reason,checks=checks)
        db.execute("update workforce_gate set ceiling=%s,decisions=decisions||%s where run=%s",
                   (ceiling,store.Jsonb([record]),run))


def close(run):
    with store.tx(worker=True) as db:
        if not db.execute("update workforce_gate set closed=true where run=%s returning run",(run,)).fetchone():
            raise Gap("Unknown allocation")
        if db.execute("""update jobs set state='cancelled',token=null where run=%s
                        and state in ('queued','running')""",(run,)).rowcount:
            db.execute("update runs set state='partial' where id=%s",(run,))


def execute(provider,run,step):
    ws=(store.PRIVATE/"operator").read_text().strip()
    choice=json.loads((store.PRIVATE/f"workforce-{run}-{step}.json").read_bytes())
    pos=step-1
    provider.pilot_run=run
    with store.tx(ws,worker=True) as db:
        g=db.execute("""select f.*,r.config from workforce_gate f join runs r on r.id=f.run
                        where f.run=%s and r.workspace=%s for update of f""",(run,ws)).fetchone()
        check(g,pos)
        if ledger(db)[1]["problems"] or db.execute("select 1 from jobs where state in ('queued','running')").fetchone():
            raise Gap("Stop and reconcile")
        action=order(g,choice,store.Settings.model_validate(g["config"]),pages(db,g))
        unit="workforce-"+str(pos)
        db.execute("update runs set state='queued' where id=%s",(run,))
        db.execute("insert into jobs(workspace,run,unit) values(%s,%s,%s)",(ws,run,unit))
    try:
        job=store.claim(only=run)
        if not job or job["unit"]!=unit or job["attempts"]!=1:
            raise Gap("Lease unavailable")
        job.update(workforce_first=True,position=pos,dispatch=action)
        provider.request(job,"search" if "query" in action else "extract",action)
        if not job["request_stats"]["reserved"]:
            raise Gap("Unexpected cache hit")
        store.finish(job,"review")
        print("Workforce-first checkpoint",step,flush=True)
    except BaseException:
        close(run)
        raise
    finally:
        provider.pilot_run=None
