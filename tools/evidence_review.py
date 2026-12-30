"""Offline before/after comparison. Source selection uses only material available before each ticket."""
import csv
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from uuid import UUID

from app.research import lead_facts,lead_pages,lead_rank,lead_permit,lead_worker
from .lead_demo import require_stage,BASE
from .recovery_stage import ROOT
from .replay_leads import archive


def load(path):
    return json.loads(path.read_bytes())


def checksum(b):
    return sha256(b).hexdigest()


def compare(p,before,cfg,asof):
    d=lead_facts.analyze(p,cfg,asof)
    row=lead_rank.project(p,d,cfg,asof)
    changes=[]
    for field in lead_facts.REQUIRED:
        old=before["fields"][field]
        new=row["fields"][field]
        if (old["value"],old["status"])!=(new["value"],new["status"]):
            changes.append(dict(field=field,before=old,after=new))
    prior=set(before["missing"])
    post=set(row["missing"])
    return dict(id=p["id"],before=6-len(prior),after=6-len(post),missing=sorted(post),
                recovered=sorted(prior-post),lost=sorted(post-prior),changes=changes,
                meal=row["fields"]["meals"],site=row["local"],complete=row["complete"],
                staff_rows=d["staff_rows"],signals=d["signals"],score=row["score"],observations=d["observations"])


def original_decisions(profiles,ops,before,cfg):
    """Fixed historical response stream. Keep results even if the new policy would skip the request."""
    retained={p["id"]:list(p["seeds"]) for p in profiles}
    decisions=[]
    for op in ops:
        ident=op["unit"]
        if op["endpoint"]=="extract":
            pages=retained[ident]
            choices=lead_pages.rank(pages,before[ident]["missing"]+["timing"],cfg.city)
            index={v["url"]:v for v in choices}
            saved={p["url"] for p in op["response"]}
            for u in op["body"]["urls"]:
                candidate=index.get(u)
                if candidate is None:
                    score,fields,why=lead_pages.assess(dict(url=u,title="",text=""),before[ident]["missing"],cfg.city)
                    candidate=dict(url=u,score=score,fields=fields,reason=why,cache="No matching snippet")
                decisions.append(dict(candidate,id=ident,ticket=op["id"],would_keep=candidate["score"]>0,
                                      outcome="Saved" if u in saved else "No saved match. Cause unknown"))
        retained[ident].extend(op["response"])
    return retained,decisions


def evaluation():
    require_stage()
    root=ROOT.parent
    previous=root/"S82-Live-Pilot-Retry"
    target=root/"S82-Evidence-First/Evidence"
    seal=load(target/"Holdout.json")
    for line in (previous/"SHA256SUMS.txt").read_text().splitlines():
        expected,name=line.split("  ",1)
        if checksum((previous/name).read_bytes())!=expected:
            raise ValueError("Check prior evidence.")
    if (previous/"Source-fingerprint.txt").read_text().strip()!=seal["baseline"]:
        raise ValueError("Wrong baseline.")
    order=load(root/"S82-Live-Pilot/Evidence/Frozen-scope.json")
    cfg=lead_permit.Config.model_validate(order["cfg"])
    ws=UUID((BASE/"operator").read_text().strip())
    profiles=lead_worker.focus_pool(cfg,ws,lead_worker.bundle(cfg,ws).read_bytes(),order["scope_sha256"])
    source=previous/"Evidence"
    ops=load(source/"Operations.json")
    first=load(source/"Initial-result.json")
    asof=date.fromisoformat(first["rows"][0]["as_of"])
    original={r["id"]:r for r in first["rows"]}
    assert set(original)==set(order["ids"])==set(seal["excluded"])
    assert all(o["status"]=="ok" and o["unit"] in original for o in ops)
    retained,decisions=original_decisions(profiles,ops,original,cfg)
    latest=[compare(dict(p,seeds=retained[p["id"]]),original[p["id"]],cfg,asof) for p in profiles]
    tried=defaultdict(set)
    for o in ops:
        if o["endpoint"]!="search":
            continue
        p=next(x for x in profiles if x["id"]==o["unit"])
        query=o["body"]["query"]
        for k in (*lead_facts.REQUIRED,"timing"):
            if query in [lead_worker.targeted(cfg,p,k,n) for n in (0,1)]:
                tried[p["id"]].add(k)
    # Reserve the original comparison rows. No labels enter discovery or the page scorer.
    ranked=root/"S82-Recovery/Ranked-Prospects.csv"
    assert checksum(ranked.read_bytes())==seal["original_csv"]
    prior={r["id"]:r for r in csv.DictReader(ranked.open(encoding="utf-8-sig",newline=""))}
    assert set(prior)-set(original)==set(seal["ids"])
    original_cfg,pool,metrics=archive(root)
    hold=[]
    pilot_hashes={lead_pages.fingerprint(r) for v in retained.values() for r in v}
    shared=0
    for p in pool:
        if p["id"] not in seal["ids"]:
            continue
        saved=prior[p["id"]]
        fields={k:dict(value=saved[k+"_value"],status=saved[k+"_status"]) for k in lead_facts.REQUIRED}
        baseline=dict(fields=fields,missing=[k for k in fields if fields[k]["status"] not in lead_facts.VALID])
        shared+=sum(lead_pages.fingerprint(r) in pilot_hashes for r in p["seeds"])
        hold.append(compare(p,baseline,original_cfg,asof))
    assert {h["id"] for h in hold}==set(seal["ids"])
    assert len(ops)==22 and len(decisions)==50
    result=dict(asof=str(asof),pilot=latest,held=hold,shared_captures=shared,archive=metrics,decisions=decisions,
        prior_search_coverage={i:sorted(x) for i,x in tried.items()},
        prior_current=sum(len(r["current"]) for r in first["rows"]),
        prior_signals=sum(len(r["signals"]) for r in first["rows"]),
        saved=Counter(p["source"] for o in ops for p in o["response"]))
    return result


if __name__=="__main__":
    from tools.lead_console import offline
    offline()
    report=evaluation()
    with (ROOT.parent/"S82-Evidence-First/Evidence/Evaluation.json").open("x",encoding="utf-8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
    for cohort in ("pilot","held"):
        rows=report[cohort]
        print(cohort,len(rows),sum(r["before"] for r in rows),sum(r["after"] for r in rows),
              "changed",sum(len(r["changes"]) for r in rows))
    print(report["archive"],report["saved"])
