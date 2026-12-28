"""Operator-supervised discovery only. No automatic transition to company research."""
import json
from threading import Thread, Event
import time

from . import store
from .pilot import available
from .provider import Gap, destination
from .discovery import cities


def plan(cfg):
    local=cities(cfg.city)[-1]
    if len(cities(cfg.city))>1:
        local=cities(cfg.city)[1]
    return [
        ("ranking",f"Größte Arbeitgeber {local} Mitarbeiter am Standort Liste Unternehmen"),
        ("midmarket",f"{local} mittelständische Unternehmen 50 bis 500 Mitarbeiter Firmenverzeichnis"),
        ("directory",f"Top Unternehmen in {local} Mitarbeiterzahl Branche Hauptsitz Ranking"),
        ("tenants",f"{local} Büropark Büromieter Unternehmen Mieter Büroflächen Vermietung"),
        ("economic",f"Wirtschaftsstandort {local} ansässige Unternehmen Beschäftigte Firmenzentralen Wirtschaftsförderung"),
        ("technology",f"IT Unternehmen {local} Software Firmen Liste Mitarbeiter Hauptsitz"),
        ("association",f"{local} Firmen Mitgliederverzeichnis Branchenverband Mitglieder Unternehmen Standort"),
        ("benefits",f"Beste Arbeitgeber {local} Unternehmen Mitarbeiter Benefits Ranking Mittelstand"),
        ("list",f"Companies headquartered in {cfg.city} Germany list local employers employees"),
        ("offices",f"{local} neue Büros Umzug Büroflächen Anmietungen Unternehmen Mitarbeitende Standort"),
        ("finance",f"Banken Versicherungen Finanzdienstleister {local} größte Arbeitgeber Mitarbeiter Hauptverwaltung Liste"),
        ("engineering",f"Ingenieurbüros Engineering Unternehmen in {local} Liste Mitarbeiter Standorte"),
        ("professional",f"Steuerberatung Wirtschaftsprüfung Beratung Kanzleien {local} größte Unternehmen Mitarbeiter"),
        ("medical",f"Medizintechnik Unternehmen {local} Hersteller Firmen Standorte Mitarbeiter Mitglieder"),
        ("media",f"Medien Verlage Agenturen Unternehmen in {local} Ranking Mitarbeiter"),
        ("logistics",f"Logistik Unternehmen {local} Verwaltung Firmenzentrale Arbeitgeber Liste"),
        ("park",f"Technologiepark {local} ansässige Firmen Mieter Unternehmen Gewerbepark"),
        ("growth",f"growing software companies based in {cfg.city} Germany 51-200 employees list"),
        ("locations",f"{local} Unternehmensstandorte Firmen mit Sitz in {local} Mitarbeiterzahl Tabelle"),
        ("workplaces",f"{local} Geschäftsberichte Standorterweiterung neue Arbeitsplätze Bürostandorte Firmen")
    ]


def ledger(db,run,n):
    r=db.execute("""select b.reserved,b.ceiling,p.reserved first,p.closed one,v.reserved previous_count,v.closed two,
       (select count(*) from usage) tickets,(select sum(measured) from usage) measured,
       (select sum(measured) from usage where run is distinct from %s) prior,
       (select count(*) from usage where run=%s and (status<>'ok' or measured is null)) problems
       from budget b cross join pilot p cross join validation v""",(run,run)).fetchone()
    if (not r or (r["reserved"],r["ceiling"],r["first"],r["one"],r["previous_count"],r["two"])!=(146,146,14,True,36,True)
            or r["prior"]!=168 or r["tickets"]!=196+n or not 0<=n<=30 or r["problems"]):
        raise Gap("Unexpected discovery ledger or unresolved response.")
    return r


def reconcile(db,report):
    m=db.execute("select run,reserved,closed from market").fetchone()
    r=ledger(db,m["run"],m["reserved"])
    left=available(report,r["tickets"],r["measured"])
    print("Free plan",report["account"]["plan_limit"],"paygo",report["account"]["paygo_usage"],
          "account",report["account"]["plan_usage"],"key",report["key"]["usage"],"key limit",report["key"]["limit"],
          "balance",left,"market",m["reserved"],"closed",m["closed"],flush=True)
    return left


def permit(provider,job):
    from .pilot import probe
    if not provider.metered or provider.pilot_run!=job["run"] or not job["config"].get("commercial"):
        raise Gap("Dedicated discovery lane required.")
    if provider.allowance<=0 or time.monotonic()>=provider.valid_until:
        balance=probe(provider)
        if balance<770+job["pending"]:
            raise Gap("Protected free balance or key limit.")
        provider.allowance=min(5,balance-770)
        provider.valid_until=time.monotonic()+90
    provider.allowance-=1


def ticket(db,job,endpoint,digest):
    # The provider already holds the run, job lease and budget locks.
    m=db.execute("""select * from market where run=%s and batch=%s and not closed
        and reserved<30 for update""",(job["run"],job["market"])).fetchone()
    if not m or job["unit"]!="market-"+str(m["batch"]) or job["position"]!=m["reserved"]:
        raise Gap("Discovery gate unavailable or stale.")
    ledger(db,m["run"],m["reserved"])
    record=dict(job["dispatch"],digest=digest,endpoint=endpoint,batch=m["batch"])
    db.execute("""update market set reserved=reserved+1,requests=requests||%s,
                closed=reserved+1=30""",(store.Jsonb([record]),))


def requests(cfg,choices,previous,hits):
    if not isinstance(choices,list) or not 1<=len(choices)<=10:
        raise Gap("Approve one bounded batch.")
    used={q["query"] for q in previous if "query" in q}
    opened={u for q in previous for u in q.get("urls",[])}
    batches=sum("urls" in q for q in previous)
    queries=plan(cfg)
    result=[]
    for choice in choices:
        if type(choice)==int and 1<=choice<=len(queries):
            category,q=queries[choice-1]
            if q in used:
                raise Gap("Already queried.")
            used.add(q)
            result.append(dict(category=category,query=q))
        elif isinstance(choice,list) and 1<=len(choice)<=5 and batches<6:
            links=[]
            for ref in choice:
                url=hits.get(ref)
                if not url or url in opened or not destination(url):
                    raise Gap("Only distinct retained search sources permitted.")
                links.append(url)
                opened.add(url)
            batches+=1
            result.append(dict(category="directory pages",urls=links))
        else:
            raise Gap("Unapproved discovery action.")
    return result


def save_review(run,choices,known=()):
    """Single write to a closed preview. Rebind every passage to this workspace's ledger."""
    from psycopg.types.json import Jsonb
    from .inventory import review
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    with store.tx(ws,worker=True) as db:
        row=db.execute("""select r.config from runs r join market m on m.run=r.id where r.id=%s
            and r.workspace=%s and m.closed and r.screening='[]'::jsonb
            and r.state='review' for update of r""",(run,ws)).fetchone()
        if not row or not choices or not row["config"]["preview"]:
            raise Gap("A closed, empty market review is required.")
        docs={f"{t['id']}.{j}":dict(d,ref=f"{t['id']}.{j}") for t in db.execute(
            "select id,response from usage where run=%s and status='ok'",(run,))
            for j,d in enumerate(t["response"],1)}
        records=review(docs,store.Settings.model_validate(row["config"]),known,choices)
        db.execute("update runs set screening=%s where id=%s and workspace=%s",(Jsonb(records),run,ws))
        return len(records)


def close(run):
    with store.tx(worker=True) as db:
        if not db.execute("update market set closed=true where run=%s returning run",(run,)).fetchone():
            raise Gap("Unbound run.")
        if db.execute("""update jobs set state='cancelled',token=null where run=%s
                     and state in ('queued','running')""",(run,)).rowcount:
            db.execute("update runs set state='partial' where id=%s",(run,))


def execute(provider,run,batch):
    from .worker import beat
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    choices=json.loads((store.PRIVATE/f"market-{run}-{batch}.json").read_bytes())
    unit="market-"+str(batch)
    with store.tx(ws,worker=True) as db:
        m=db.execute("""update market set batch=batch+1 where run=%s and batch=%s and not closed
          returning *""",(run,batch-1)).fetchone()
        if not m or db.execute("select 1 from jobs where state in ('queued','running')").fetchone():
            raise Gap("Check sequence and jobs.")
        ledger(db,run,m["reserved"])
        cfg=store.Settings.model_validate(db.execute("select config from runs where id=%s and workspace=%s",
                                                     (run,ws)).fetchone()["config"])
        hits={f"{t['id']}.{j}":r["url"] for t in db.execute(
            "select id,response from usage where run=%s and endpoint='search' and status='ok'",(run,))
            for j,r in enumerate(t["response"],1)}
        actions=requests(cfg,choices,m["requests"],hits)
        if len(actions)>30-m["reserved"] or not cfg.preview:
            raise Gap("Outside discovery limit.")
        db.execute("update runs set state='queued' where id=%s",(run,))
        db.execute("insert into jobs(workspace,run,unit) values(%s,%s,%s)",(ws,run,unit))
    stop=Event()
    try:
        job=store.claim(only=run)
        if not job or job["unit"]!=unit or job["attempts"]!=1:
            raise Gap("Discovery lease unavailable.")
        Thread(target=beat,args=(job,stop),daemon=True).start()
        provider.pilot_run=run
        for i,action in enumerate(actions):
            job.update(market=batch,dispatch=action,position=m["reserved"]+i,pending=len(actions)-i)
            if "urls" in action:
                time.sleep(cfg.domain_delay)
            provider.request(job,"search" if "query" in action else "extract",action)
            if not job["request_stats"]["reserved"]:
                raise Gap("Unexpected cached dispatch.")
        store.finish(job,"review")
        print("Discovery checkpoint",batch,"reserved",m["reserved"]+len(actions),flush=True)
    except BaseException:
        close(run)
        raise
    finally:
        stop.set()
        provider.pilot_run=None
