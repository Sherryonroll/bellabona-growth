"""One-shot private v2 evaluation with a separate known-set replay."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from math import ceil
from time import monotonic

from app.research.evidence import evaluate
from app.research.model import interpret
from app.research.store import Settings
from . import recovery_holdout, research_holdout
from .research_eval import report


def value(c):
    if c["field"]=="local":
        return [c[k] for k in ("kind","lower","upper","approximate")]
    if c["field"]=="buyer":
        return [c["person"],c["relevant"],c["authority"]]
    return c["value"]


def run(folder,fresh):
    path=folder/("holdout-v2.jsonl" if fresh else "known-v1.jsonl")
    cases=recovery_holdout.CASES if fresh else research_holdout.CASES
    cfg=Settings(city="Nuremberg",persona="Office Manager")
    with path.open("x",encoding="utf-8") as file:
        for i,(text,field,expected,*name) in enumerate(cases):
            profile={"id":f"test{i}.de"}
            if fresh:
                profile.update(legal="Lichtfaden GmbH",aliases=["Sternfaden GmbH"])
            row=dict(source="extract",title="Synthetic",url="https://"+profile["id"]+("/team/" if fresh else "/"),
                     retrieved="2026-12-27T00:00:00Z",text=text,published=None)
            start=monotonic()
            result=evaluate(profile,[row],cfg,interpret)
            claims=[c for c in result["claims"] if c["field"]==field]
            actual=[value(c) if fresh else c["value"] for c in claims if c["status"]=="supported"]
            buyers=[c.get("person") for c in claims if field=="buyer"]
            extras=[(c["field"],c["value"]) for c in result["claims"] if c["field"]!=field and c["status"]=="supported"]
            json.dump(dict(i=i,field=field,expected=expected,actual=actual,name=next(iter(name),None),buyers=buyers,
                           checks=result["checks"],extras=extras,ms=round(1000*(monotonic()-start))),file)
            file.write("\n")
            file.flush()
    if not fresh:
        report(path)
    else:
        metrics(path)


def metrics(path):
    rows=[json.loads(line) for line in path.read_text().splitlines()]
    def count(items):
        return dict(n=len(items),positives=sum(bool(r["expected"]) for r in items),
                    correct=sum(r["actual"]==[r["expected"]] for r in items),
                    accepted=sum(len(r["actual"]) for r in items),
                    correct_abstain=sum(not r["actual"] and not r["expected"] for r in items),
                    incorrect_abstain=sum(not r["actual"] and bool(r["expected"]) for r in items))
    for label,fields in (("all",None),("workforce",["local"]),("professional",["buyer"]),
                         ("events",["hiring","move"]),("meals",["lunch","employer_lunch"])):
        print(label,count([r for r in rows if not fields or r["field"] in fields]))
    calls=[c for r in rows for c in r["checks"]]
    print("valid",sum(c["status"] in ("review","supported") for c in calls),len(calls))
    for group in (rows,calls):
        times=sorted(c["ms"] for c in group if "ms" in c)
        if times:
            print("median, p95 ms",median(times),times[ceil(.95*len(times))-1])
    print("mismatches and extra fields",[(r["i"],r["actual"],r["extras"]) for r in rows
           if r["extras"] or r["actual"]!=([r["expected"]] if r["expected"] else [])])


if __name__=="__main__":
    folder=Path("private/s3-fix")
    folder.mkdir(exist_ok=True,parents=True)
    assert sha256(Path(recovery_holdout.__file__).read_bytes()).hexdigest()=="10ba84f2f8d44c98e36add48e05f6660976f22dedea936d84a7ee5478d49941d"
    run(folder,True)
    run(folder,False)
