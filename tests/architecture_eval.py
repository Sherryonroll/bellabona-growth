"""Frozen offline measurement. By default capture model proposals only once."""
from hashlib import sha256
from pathlib import Path
import json
import time
from app.research.model import interpret
from app.research.proposals import passage
from app.research.store import Settings
from . import architecture_holdout, architecture_confirmation
import sys
VERSION="v3" if "--first" in sys.argv else "v4"
frozen=architecture_holdout if VERSION=="v3" else architecture_confirmation

DIR=Path("private/s3-final")
CFG=Settings(city="Nuremberg",persona="Office Manager")
ORG={"id":"fadenwerk.de","legal":"Fadenwerk GmbH","aliases":[]}
HASH="e487e45c8786fb14e179075516d52a3fb7e69f9d8c821a17555a39cca0a97838" if VERSION=="v4" else "9f138e9f12ee49dc7e28c4725a986f12e41062f23c7428f8d073256eeee35f27"

if "--final" in sys.argv:
    from . import architecture_final as frozen
    VERSION="v5"
    HASH="039467929417fcdc0e49dabb581978ce95e12145205a99d5197b37703bc253da"


def fixtures():
    assert sha256(Path(frozen.__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==HASH
    for i,(path,text,expected,ambiguous) in enumerate(frozen.CASES):
        row=dict(url="https://fadenwerk.de/"+path,title="Fadenwerk GmbH",text=text,
                 retrieved="2026-12-27T18:00:00Z",source="extract",published=None)
        yield i,row,expected,ambiguous


def capture():
    DIR.mkdir(exist_ok=True,parents=True)
    with (DIR/f"{VERSION}-proposals.jsonl").open("x",encoding="utf-8") as f:
        for i,row,_,_ in fixtures():
            start=time.monotonic()
            packet=passage(ORG,row,CFG)
            result=interpret(packet) if packet else {"status":"quarantined"}
            f.write(json.dumps(dict(i=i,packet=packet,result=result,ms=round(1000*(time.monotonic()-start))))+"\n")
            f.flush()
            if i%8==7:
                print(i+1,"passages processed",flush=True)


def score():
    from app.research.evidence import evaluate
    from collections import Counter
    from statistics import median
    from math import ceil
    # Normalize only literal dates from the positive fixtures, independent of the application parser.
    EVENT_DATES={14:"2026-12-11",15:"2026-12-01",18:"2026-09-18",19:"2026-06-08",20:"2026-04-03"}
    if VERSION!="v3":
        EVENT_DATES=frozen.EVENT_DATES
    source=list(map(json.loads,(DIR/f"{VERSION}-proposals.jsonl").read_bytes().splitlines()))
    assert len(source)==len(frozen.CASES)
    totals={}; cases=[]; times=[]
    def signature(c):
        return c["field"],c.get("person",c["value"]),c.get("event")
    for i,row,expected,ambiguous in fixtures():
        prior=source[i]
        assert prior["i"]==i and passage(ORG,row,CFG)==prior["packet"]
        raw=prior["result"].get("claims",[])
        gold={(k,v,EVENT_DATES.get(i) if k in ("move","hiring") else None) for k,v in expected.items()}
        started=time.perf_counter()
        direct=evaluate(ORG,[row],CFG,None)
        det_ms=(time.perf_counter()-started)*1000
        started=time.perf_counter()
        final=evaluate(ORG,[row],CFG,lambda packet:prior["result"])
        combined_ms=(time.perf_counter()-started)*1000+prior["ms"]
        times.append([det_ms,prior["ms"],combined_ms])
        def accepted(doc):
            return {c["ref"]:signature(c) for c in doc["claims"] if c["field"] in
                    ("local","buyer","industry","address","move","hiring","lunch","employer_lunch") and c["status"]=="supported"}
        base=set(accepted(direct).values())
        complete=accepted(final)
        judged=final["checks"][0]["decisions"] if final["checks"] else []
        validated={complete[ref] for ref in judged if ref in complete}
        combined=set(complete.values())
        def proposed(c):
            return c["field"],c["value"],c["date"]
        model={proposed(c) for c in raw}
        outputs={"rules":base,"raw":model,"validated":validated,"combined":combined}
        for name,results in outputs.items():
            for field in ("all","local","buyer","industry","address","move","hiring","lunch","employer_lunch","ambiguous_de"):
                if field=="ambiguous_de" and not ambiguous:
                    continue
                truth={k for k in gold if field in ("all","ambiguous_de",k[0])}
                actual={k for k in results if field in ("all","ambiguous_de",k[0])}
                totals.setdefault(name,{}).setdefault(field,Counter()).update(
                    cases=1,expected=len(truth),accepted=len(actual),correct=len(actual&truth),
                    unsupported=len(actual-truth),missed=len(truth-actual),correct_abstain=int(not truth and not actual))
        cases.append(dict(i=i,expected=list(gold),**{k:list(v) for k,v in outputs.items()},
            unique_ai=list((validated-base)&gold),unique_rules=list((base-validated)&gold),
            lost=list((base&gold)-combined),raw_count=len(raw),
            false_rejected=sum(proposed(c) not in gold and ref not in complete for c,ref in zip(raw,judged)),
            true_rejected=sum(proposed(c) in gold and ref not in complete for c,ref in zip(raw,judged)),
            decisions=judged))
    latency={}
    for idx,name in enumerate(("rules","local_path","combined")):
        values=sorted(t[idx] for t in times)
        latency[name]=[round(median(values),2),round(values[ceil(.95*len(values))-1],2)]
    out=dict(metrics=totals,latency=latency,cases=cases,statuses=Counter(x["result"]["status"] for x in source))
    with (DIR/f"{VERSION}-results.json").open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2)
    print(out["statuses"],latency)
    for name in totals:
        print(name,totals[name]["all"],"ambiguous",totals[name]["ambiguous_de"])
    print({key:sum(len(c[key]) if isinstance(c[key],list) else c[key] for c in cases)
           for key in ("unique_ai","unique_rules","lost","raw_count","false_rejected","true_rejected")})


if __name__=="__main__":
    capture()
    score()
