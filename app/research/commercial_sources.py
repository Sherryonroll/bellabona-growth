"""Conservative first-party commercial observations and fresh-site prioritization."""
import re
import time

from . import store
from .sources import select, root
from .subjects import key
from .workforce import STAFF


def prioritize(pool, job, cfg):
    known=set()
    if job and job.get("workspace"):
        with store.tx(job["workspace"],worker=True) as db:
            known={r["identity"] for r in db.execute("""select distinct identity from companies c
                join runs r on r.id=c.run where r.config->>'city'=%s and c.run<>%s""",
                (cfg.city,job["run"]))}
    def order(p):
        text=" ".join(r["text"] for r in p["seeds"]+p.get("origins",[]))
        return (p["id"] in known, not bool(STAFF.search(text)), not bool(p.get("legal")),
                p["priority"]!="Priority", -len(p["seeds"]),p["id"])
    found={}
    for p in sorted(pool,key=order):
        p["previously_seen"]=p["id"] in known
        found.setdefault(key(p["name"]),p)
    return list(found.values())


def retrieve(provider,job,cfg,profile,rows,audit,asked):
    """Spend only the agreed per-employer cap. Reassess after each targeted extract."""
    from .provider import Gap
    from .worker import classify
    from .ranking import rank
    capacity=min(job["ceiling"],8)
    if capacity<2:
        raise Gap("No targeted search and extract pair authorized. Review the dry run.")
    attempted=[]
    while capacity>=2:
        doc=classify(profile,rows,cfg,None,[])
        row=dict(name=profile["name"],domain=profile["id"],id=None,document=doc,
                 domain_basis=profile.get("domain_basis"),ambiguous=profile.get("ambiguous") or
                 profile.get("indicators",{}).get("entity_review"))
        rank(dict(rows=[row],run=dict(id=job["run"],config=cfg.model_dump())))
        draft=row["commercial"]["research"]
        if not attempted:
            capacity=min(capacity,draft["maximum"])
            if capacity<2:
                break
        allowed=profile.get("focus")
        choice=next((x for x in draft["categories"] if x["options"] and x["category"] not in asked
                     and not draft["hold"] and (allowed is None or x["category"] in allowed)),None)
        if not choice:
            break
        query=choice["options"][0]["query"]
        if query in attempted:
            break
        attempted.append(query)
        asked.append(choice["category"])
        job["planned_queries"]=attempted
        hits=provider.request(job,"search",{"query":query})
        capacity-=1
        rows.extend(r for r in hits if root(r["url"])==profile["id"])
        if extract_batch(provider,job,cfg,profile,rows,audit,choice["category"],hits):
            capacity-=1
        # A low-yield result should trigger review before broadening the search.
        if not hits or len(asked)>=4:
            break
    if not asked:
        raise Gap("Deferred. Check identity, current evidence or eligibility.")


def extract_batch(provider,job,cfg,profile,rows,audit,category,hits):
    links,decisions=select(rows,profile,cfg)
    if category in ("buyer","lunch","benefits","hiring","move"):
        relevant={r["url"] for r in hits if root(r["url"])==profile["id"]}
        links,decisions=select([r for r in rows if r["url"] in relevant],profile,cfg)
    audit.extend(dict(item,category=category) for item in decisions)
    if links:
        time.sleep(cfg.domain_delay)
        pages=provider.request(job,"extract",{"urls":links})
        for page in pages:
            if page["url"] in links:
                title=next((r["title"] for r in rows if r["url"]==page["url"]),None)
                rows.append(dict(page,title=title or page["title"]))
    return bool(links)


RULES=[
    ("provision","Planned canteen",r"kantine (?:ist )?geplant|planned canteen"),
    ("provision","External provider",r"mittagessen liefert uns|unser cateringanbieter ist|our lunch provider is"),
    ("provision","Partial coverage",r"(?:kantine|betriebsrestaurant) (?:öffnet|ist geöffnet) nur (?:am |von )?(?:montag|dienstag|mittwoch|donnerstag|freitag)|canteen opens only on"),
    ("provision","Dissatisfaction",r"(?:mitarbeitende|beschäftigte) sind unzufrieden mit (?:der kantine|dem mittagessen)|employees are dissatisfied with our canteen"),
    ("provision","Adequate service",r"kantine deckt unseren (?:gesamten )?bedarf|canteen meets all our needs"),
    ("provision","Replacement sought",r"wir suchen einen neuen cateringanbieter|we are replacing our lunch provider"),
    ("presence","Regular attendance",r"arbeiten (?:regelmäßig|täglich) vor ort|regularly work on site"),
    ("presence","Hybrid",r"wir arbeiten hybrid|we work hybrid"),
    ("funding","Employer-funded benefit",r"wir (?:bezahlen|finanzieren) das deutschlandticket|we fund employee transport"),
    ("policy","Return to office",r"wir kehren ins büro zurück|we are returning to the office"),
    ("policy","Benefit expansion",r"wir erweitern unsere zusatzleistungen|we are expanding employee benefits"),
    ("policy","Workplace expansion",r"wir haben unser büro erweitert|we expanded our office"),
    ("policy","Catering change",r"wir haben den cateringanbieter gewechselt|we changed our catering provider"),
    ("policy","Consolidation",r"wir legen unsere büros zusammen|we are consolidating offices")
]


def policies(line,put):
    if re.search(r"(?i)\b(?:kein\w*|nicht|nie|no|never|not|former|if|wenn|früher|customer|beispiel|könnte|would|kunde\w*|war|were)\b|\?",line):
        return
    for field,value,pattern in RULES:
        m=re.search(pattern,line,re.I)
        if m:
            put(field,value,m[0],"Direct local policy wording",scope="site",independent=True)
    m=re.search(r"(?i)\b(montags|dienstags|mittwochs|donnerstags|freitags) (?:arbeiten|sind) (\d{1,5}) (?:Mitarbeiter|Beschäftigte|Personen) vor Ort",line)
    if m and int(m[2]):
        put("presence","Weekday attendance",m[0],"Explicit weekday attendance, not headcount",
            weekday=m[1].lower(),attendance=int(m[2]),scope="site",independent=True)
    m=re.search(r"\b(?:im|am) ((?:Businesspark|Büropark|Gewerbepark) [A-ZÄÖÜ][\w-]{2,40})\b",line)
    if m:
        put("park",m[1],m[0],"Named business park",scope="site",independent=True)


def multi_city(line,city,put,today,cfg):
    """Only explicit same-role, two-office openings, with a specific posting date."""
    from .events import ROLE, publication, stamp
    pair=re.search(r"(?:Standorte|offices in) ("+city+r") (?:und|and) ([A-ZÄÖÜ][a-zäöüß-]{2,})\b",line)
    if not pair or not re.search(ROLE,line,re.I) or not re.search(r"wir suchen|we are hiring",line,re.I):
        return
    if re.search(r"(?i)remote|nicht |kein|abgelaufen|closed|besetzt|expired|kunden|our client|deadline|bewerbungsfrist",line):
        return
    posted=publication(line)
    if posted and 0<=(today-stamp(posted)).days<=cfg.hiring_days:
        put("hiring","Multi-city office / HR vacancy",pair[0],"Explicit shared vacancy. Check assigned office.",
            posting_date=posted,event=None,multi_city=True,independent=True,freshness="recent")
