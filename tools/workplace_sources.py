"""Operator-only enrichment of reviewed identities. No arbitrary browser-provided URL."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import csv
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from uuid import UUID

from app.research import workplace_pages as pub
from app.research import lead_account,lead_pilot

def load(path):
    return json.loads(path.read_bytes())

def archive():
    base=lead_account.archive()
    old=base/"S82-Regional-Recovery"
    folder=base/"S82-Final"/"Evidence"
    return old,folder

def write(path,payload):
    with path.open("x",encoding="utf-8") as f:
        json.dump(payload,f,ensure_ascii=False)

def records(name):
    old,_=archive()
    with (old/(name+".csv")).open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))

def stage(letter):
    old,_=archive()
    return load(old/"Evidence"/("Stage-"+letter)/"Receipt-records.json")

def baseline():
    old,folder=archive()
    expected=load(folder/"Source-scope.json")
    if expected["owner"]!=str(lead_pilot.workspace()):raise ValueError("Invalid owner")
    manifest=(old/"SHA256SUMS.txt").read_bytes()
    if sha256(manifest).hexdigest()!=expected["manifest"]:raise ValueError("Changed baseline")
    for line in manifest.decode().splitlines():
        code,name=line.split("  ",1)
        if name.endswith((".csv","Receipt-records.json","Shutdown.json","Review.json")):
            path=(old/name).resolve()
            if old.resolve() not in path.parents or sha256(path.read_bytes()).hexdigest()!=code:
                raise ValueError("Original evidence changed")
    batch=stage("D")
    if batch["run"]["id"]!=expected["run"] or not batch["order"]["closed"]:raise ValueError("Run mismatch")
    UUID(expected["run"])
    return batch,expected

def priority(link):
    url=link.lower()
    return next((i for i,v in enumerate((
        "nuernberg|nürnberg|nuremberg|erlangen|fuerth|cadolzburg|schwabach",
        "benefit|vorteile|umwelt|nachhaltig|employer|arbeitgeber|faq|zahlen|facts|jahresbericht",
        "impressum|management|ansprechpartner|geschaeftsf|team$|team/$|leitung",
        "ueber-uns|/unternehmen/?$|/karriere/?$|location|standort|/company/?$|/career",
        "mitarbeiter|kultur|press|jobs|personal")) if re.search(v,url)),9)

def gather(plan):
    identity,sites,seed_urls,capacity=plan
    _,folder=archive()
    dest=folder/"Public"/(sha256(identity.encode()).hexdigest()+".json")
    if dest.exists():return "cached"
    reader=pub.Reader(sites,limit=capacity+4)
    attempts=[]
    documents=[]
    queue=dict(seed_urls)
    while queue and len(documents)<capacity and len(attempts)<capacity+3 and reader.count<reader.limit:
        url=min(queue,key=lambda link:(0 if queue[link]=="Suggested URL" else 1 if queue[link]=="Site" else 2,priority(link),len(link)))
        origin=queue.pop(url)
        if url in reader.seen or not pub.approved(url,sites):continue
        if urlsplit(url).hostname in reader.blocked:continue
        try:
            page,links=reader.fetch(url)
            for rules in reader.memo.values():
                for x in re.findall(r"(?im)^sitemap:\s*(https://[^\s]+)",rules or "")[:1]:
                    if pub.approved(x,sites) and x.endswith(".xml"):queue.setdefault(x,"Declared sitemap")
            for x in links:
                if priority(x)<=4:queue.setdefault(x,"Public navigation")
            page.update(origin=origin,identity=identity,source="extract")
            if not any(x["document_hash"]==page["document_hash"] for x in documents):
                documents.append(page)
            status="OK"
        except Exception as exc:
            status=type(exc).__name__
            if type(exc)==ValueError and re.fullmatch(r"[a-zA-Z0-9 /]{1,41}",str(exc)):status=str(exc)
        attempts.append(dict(url=url,origin=origin,status=status))
    write(dest,dict(id=identity,documents=documents,attempts=attempts,requests=reader.count))
    return len(documents)

def plans():
    batch,scope=baseline()
    work={r["id"] for r in records("Reviewed-Workplaces")}
    approved=set(scope["domains"])
    candidates={r["id"] for r in batch["rows"] if not r["local"] and r["fields"]["website"]["ref"]}
    if not approved<=work|candidates:raise ValueError("Identity scope")
    existing={c["identity"]:c for c in batch["company"]}
    for identity in sorted(approved,key=lambda i:(i not in scope['sources'],i not in work,i)):
        if not re.fullmatch(r"[a-z0-9-]+\.[a-z]{2,6}",identity):raise ValueError("Domain")
        approved_urls=scope['sources'].get(identity,[])
        hosts={identity,"www."+identity}
        hosts.update(urlsplit(url).hostname for url in approved_urls)
        p=existing[identity]
        old=p["profile"]["seeds"]+p["document"]["pages"]
        urls={x["url"] for x in old if pub.approved(x["url"],hosts)}
        home=max((identity,"www."+identity),key=lambda h:sum(urlsplit(url).hostname==h for url in urls))
        seeds=[(url,"Suggested URL") for url in approved_urls]
        seeds.append(("https://"+home+"/","Site"))
        seeds.extend((url,"Earlier receipt") for url in sorted(urls) if priority(url)<5 and url not in approved_urls)
        yield identity,hosts,seeds,6 if identity in work else 4

def main():
    _,folder=archive()
    (folder/"Public").mkdir(exist_ok=True)
    tasks=list(plans())
    assert len(tasks)<=65
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i,n in enumerate(pool.map(gather,tasks),1):
            print("Workplace",i,"of",len(tasks),n,flush=True)

if __name__=="__main__":
    main()
