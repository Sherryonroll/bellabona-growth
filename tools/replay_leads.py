"""Read-only adapter for a frozen assessment archive. No dependency from normal research."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from app.research import founder, lead_facts as facts, lead_rank
from app.research.store import Settings

FIELDS={"local workforce":"workforce","canteen status":"canteen","decision-maker":"buyer","industry":"industry",
        "website":"website","address":"address"}


def norm(t):
    return re.sub(r"\W+","",t.casefold().replace("straße","str").replace("strasse","str"))


def retained_fields(old, pages):
    """Preserve prior review status and citation. Do not silently upgrade weak evidence."""
    def match(pattern,needle=None):
        def strength(e):
            return (int(bool(needle and any(norm(needle) in p for p in pages[e["url"]]))),
                    int(needle and norm(needle) in norm(e["fact"]) or False),
                    bool(re.search(pattern,e["label"],re.I)))
        return max(old["evidence"],key=strength)
    def prior(value,e,status="Verified",**info):
        return facts.fact(value,status,e,e["fact"],scope=info.pop("scope","Workplace"),
                     method="Retained review · "+old["key"]+" · "+e["id"],confidence="Moderate" if status=="Verified" else "Limited",**info)
    address=match("workplace",old["workplace"].split(",")[0])
    fields=dict(website=prior(old["website"],address,scope="Employer"),
                address=prior(old["workplace"],address,city=old["city"]))
    if old["industry"]!="Unknown":
        fields["industry"]=prior(old["industry"],match("industry",old["industry"]),scope="Employer")
    if old["estimate"]:
        digits=[int(t.replace(",","")) for t in re.findall(r"\d[\d,]*",old["estimate"])]
        state=("Historical" if "Historical" in old["confidence"] else
               "Conflicting" if len(digits)>1 else "Supported estimate")
        e=match("workforce|directory",str(digits[0]))
        fields["workforce"]=prior(old["estimate"],e,state,lower=digits[0],upper=digits[-1],basis=old["method"])
    if old["canteen"]!="Unknown":
        fields["canteen"]=prior("Confirmed canteen",match("canteen","kantine"),"Historical")
    if old["person"]:
        e=next(x for x in old["evidence"] if x["url"]==old["professional_source"])
        role=old["role"]
        state="Historical" if re.search(r"\b20\d\d\b",role) else "Needs review" if "global" in role.lower() else "Verified"
        fields["buyer"]=prior(old["person"]+" · "+role,e,state,scope="Employer",person=old["person"],role=role,
                              employer=old["company"],authority=False)
    return fields


def archive(root):
    folder=root/"s4-final"
    for manifest in (folder/"artifacts.sha256",root/"s5/artifacts.sha256"):
        for line in manifest.read_text(encoding="utf-8-sig").splitlines():
            target=(root.parent/line[66:]).resolve()
            if not target.is_relative_to(root) or hashlib.sha256(target.read_bytes()).hexdigest()!=line[:64]:
                raise ValueError("Check original review archive.")
    reviewed=json.loads((folder/"reviewed.json").read_bytes())
    founder.validate(reviewed)
    seq=json.loads((root/"s5/Outreach_Sequences.json").read_bytes())["records"]
    assert len(seq)==10 and all(a["key"]==b["key"] and a["rank"]==b["rank"] and a["company"]==b["company"]
        and len(b["messages"])==6 for a,b in zip(reviewed,seq))
    profiles={v["key"]:v for v in reviewed}
    base={s["id"]:s for s in json.loads((root/"s4-aligned/inventory.json").read_bytes())}
    pages=json.loads((folder/"pages.json").read_bytes())
    by_url=defaultdict(list)
    by_host=defaultdict(set)
    words=[]
    for i,t in enumerate(pages):
        by_url[t["url"]].append(i)
        by_host[urlsplit(t["url"]).hostname.removeprefix("www.")].add(i)
        words.append(norm(t["title"]+" "+t["text"]))
    cleaned=defaultdict(list,{u:[words[i] for i in indices] for u,indices in by_url.items()})
    publications=defaultdict(set)
    for page in pages:
        if page.get("published"):
            publications[page["url"]].add(page["published"])
    for old in reviewed:
        for e in old["evidence"]:
            stamps=publications[e["url"]]
            if len(stamps)==1 and not e.get("published"):
                e["published"]=next(iter(stamps))
    labels=list(csv.DictReader((folder/"Inventory_audit.csv").open(encoding="utf-8-sig")))
    assert len({x["id"] for x in labels})==len(labels)==len(base)
    pool=[]
    assigned=set()
    for label in labels:
        key=label["id"]
        record=base[key]
        old=profiles.get(key)
        name=old["company"] if old else label["label"]
        domain=urlsplit(old["website"]).hostname.removeprefix("www.") if old else record["domain"]
        if domain=="Unknown":
            domain=""
        selected=set()
        for u in record["urls"]+(old["sources"] if old else []):
            selected.update(by_url.get(u,[]))
        for h,idx in by_host.items():
            if facts.related(h,domain):
                selected.update(idx)
        term=norm(re.sub(r"(?i)\s+(?:gmbh|ag|kg|se)(?:\s+&.*)?$","",name))
        if len(term)>=5:
            selected.update(i for i,s in enumerate(words) if term in s)
        assigned.update(selected)
        candidates=[pages[i] for i in sorted(selected)]
        category=label["classification"]
        if not domain:
            from app.research.subjects import association
            hosts={urlsplit(t["url"]).hostname.removeprefix("www.") for t in candidates
                   if facts.destination(t["url"]) and association(name,t)}
            if len(hosts)==1:
                domain=next(iter(hosts))
        pool.append(dict(id=key,domain=domain,name=name,origin=category,seeds=candidates,
            prior=retained_fields(old,cleaned) if old else {},legacy_rank=old["rank"] if old else None,
            old_missing=old["missing"] if old else [],hold=True,
            ceiling=0,ambiguous=not old and bool(re.search(r"(?i)asset sale|unresolved|multiple entities|publisher|outside|invalid",
            category+" "+label["reason"])),priority=(old["rank"] if old else
            40 if category=="Recoverable commercial evidence" else 60 if record.get("scale") else 80)))
    pool.sort(key=lambda t:(t["priority"],len(t["old_missing"]),t["id"]))
    cfg=Settings(city=reviewed[0]["city"],persona="Office Manager",commercial=True,target=50)
    return cfg,pool,dict(captures=len(pages),urls=len(by_url),assigned=len(assigned),
        unassigned=len(pages)-len(assigned),reviewed=len(reviewed),labels=len(pool),steps=sum(len(s["messages"]) for s in seq))


def focus(pool,rows,limit):
    """Prioritize reviewed workplaces closest to completion. Only verified domains, once each."""
    selected=[]
    known=set()
    index={p["id"]:p for p in pool}
    def priority(row):
        return len(row["missing"]),-row["score"],row["rank"]
    for row in sorted(lead_rank.select(rows,"ranked"),key=priority):
        p=index[row["id"]]
        host=p.get("domain")
        if (not row["missing"] or row["stage"] in ("Resolve conflict","Outside size","Coverage review")
                or not p.get("legacy_rank") or not host or host in known
                or not any(facts.related(facts.destination(t["url"]),host) for t in p["seeds"])):
            continue
        known.add(host)
        selected.append(dict(p,hold=True,ceiling=5,origin="Retained workplace follow-up"))
        if len(selected)==limit:
            break
    return selected


def report(pool,rows,metrics,folder):
    folder.mkdir(parents=True,exist_ok=True)
    by_id={r["id"]:r for r in rows}
    previous=[by_id[p["id"]] for p in pool if p["legacy_rank"]]
    cells=[]
    for p in pool:
        for missing in p.get("old_missing",[]):
            field=FIELDS[missing]
            r=by_id[p["id"]]
            v=r["fields"][field]
            cells.append(dict(key=p["id"],company=r["company"],field=field,after=v["status"],
                supported=field not in r["missing"],value=v["value"],method=v["method"],source=v["url"],
                observed=v["retrieved"],ref=v["ref"],next_check=lead_rank.ACTIONS[field]))
    assert len(cells)==sum(len(p.get("old_missing",[])) for p in pool)
    with (folder/"Missing-Cells.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.writer(stream,quoting=csv.QUOTE_ALL)
        writer.writerow(cells[0])
        writer.writerows([lead_rank.safe(v) for v in c.values()] for c in cells)
    for name,kind in [("Current-Inventory","inventory"),("Ranked-Prospects","ranked"),("Assessment-Ready","complete")]:
        (folder/(name+".csv")).write_bytes(lead_rank.export(lead_rank.select(rows,kind)))
    metrics.update({k:sum(r[k] for r in rows) for k in ("local","complete","buyer","eligible","qualified","icp")})
    metrics.update(previous_local=sum(r["local"] for r in previous),old_gaps=len(cells),
        closed=sum(c["supported"] for c in cells),open=sum(not c["supported"] for c in cells),
        remaining_strict=sum(len(r["missing"]) for r in previous),
        estimates=Counter(r["fields"]["workforce"]["status"] for r in rows if r["local"]),
        meals=Counter(r["fields"]["meals"]["value"] for r in rows if r["local"]),
        canteen=Counter(r["fields"]["canteen"]["status"] for r in rows if r["local"]),
        roles=Counter(r["fields"]["buyer"]["status"] for r in rows if r["local"]),
        functional=sum(r["buyer"] and not re.search("geschäftsführ|managing director",r["fields"]["buyer"]["role"],re.I) for r in rows if r["local"]),
        verified_events=sum(len(r["current"]) for r in rows),
        signals=Counter(e["status"] for r in rows for e in r["signals"]),
        comparisons={r["id"]:[r["legacy_rank"],r["rank"]] for r in rows if r["rank"] or r["legacy_rank"]})
    (folder/"Recovery-Metrics.json").write_text(json.dumps(metrics,ensure_ascii=False,indent=2),encoding="utf-8")
    print({k:v for k,v in metrics.items() if k!="comparisons"})


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("archive",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    cfg,pool,metrics=archive(args.archive.resolve())
    result=lead_rank.rank([lead_rank.project(p,facts.analyze(p,cfg),cfg) for p in pool])
    report(pool,result,metrics,args.output)
