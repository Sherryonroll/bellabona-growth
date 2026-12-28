"""Frozen field-level evaluation, isolated real local inference. No Tavily calls."""
from pathlib import Path
from statistics import median
from math import ceil
import json
from app.research.model import interpret
from app.research.evidence import evaluate
from app.research.store import Settings
from .research_holdout import CASES


def run():
    path=Path("private/research/holdout-v1.jsonl")
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open("x",encoding="utf-8") as file:
        for i,(text,field,expected,name) in enumerate(CASES):
            domain=f"test{i}.de"
            cfg=Settings(city="Nuremberg",persona="Office Manager")
            row=dict(source="extract",title="Synthetic",url=f"https://{domain}/",retrieved="2026-12-27T00:00:00Z",
                     text=text,published=None)
            result=evaluate({"id":domain},[row],cfg,interpret)
            claims=[c for c in result["claims"] if c["field"]==field]
            actual=[c["value"] for c in claims if c["status"]=="supported"]
            buyers=[c.get("person") for c in claims if field=="buyer"]
            json.dump(dict(i=i,field=field,expected=expected,actual=actual,name=name,buyers=buyers,checks=result["checks"]),file)
            file.write("\n")
            file.flush()
    report(path)


def report(path):
    rows=[json.loads(line) for line in path.read_text().splitlines()]
    calls=[c for r in rows for c in r["checks"]]
    times=sorted(c["ms"] for c in calls if "ms" in c)
    print("trials",len(rows),"valid",sum(c["status"] in ("review","supported") for c in calls),"/",len(calls))
    if times:
        print("median, p95 ms",median(times),times[ceil(.95*len(times))-1])
    for key in ["all","local","buyer","signals"]:
        subset=[r for r in rows if key=="all" or r["field"]==key or key=="signals" and r["field"] in ("move","hiring")]
        print(key,"n, target, correct accepted, accepted, abstain, exact decisions, role matches",len(subset),
            sum(bool(r["expected"]) for r in subset),sum(r["expected"] in r["actual"] for r in subset),
            sum(len(r["actual"]) for r in subset),sum(not r["actual"] for r in subset),
            sum(r["actual"]==([r["expected"]] if r["expected"] else []) and
                r["buyers"]==([r["name"]] if r["name"] else []) for r in subset),
            sum(r["name"] in r["buyers"] for r in subset))
    print("Unexpected accepted fields",[(r["i"],r["field"]) for r in rows if r["actual"] and r["expected"] not in r["actual"]])


if __name__=="__main__":
    run()
