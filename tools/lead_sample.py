"""Dry run against the frozen evidence. No provider, database or credentials."""
import argparse
import hashlib
from collections import Counter
from pathlib import Path
from uuid import uuid4

from app.research import lead_facts,lead_rank,lead_worker,lead_permit
from .replay_leads import archive,focus


def simulate(city,persona,pool,size):
    cfg=lead_permit.Config(city=city,persona=persona,commercial=True,grant_id=str(uuid4()),
        provider="fixture",target=size,pool_limit=size)
    projected=lead_rank.rank([lead_rank.project(p,lead_facts.analyze(p,cfg),cfg)
                              for p in pool if p.get("legacy_rank")])
    selected=focus(pool,projected,size)
    # Exercise scope and tamper checks in memory. No live order is created or written.
    workspace=uuid4()
    packet=lead_worker.focus_bytes(cfg,workspace,selected)
    checked=lead_worker.focus_pool(cfg,workspace,packet,hashlib.sha256(packet).hexdigest())
    calls=Counter()
    for profile in checked:
        # Empty new responses model searches finding no new links. Results are not provider estimates.
        recorded=lead_worker.Recorded([])
        doc=lead_worker.enrich(profile,cfg,{},recorded)
        calls.update(recorded.calls)
        print(profile["id"],", ".join(doc["attempted"]),dict(Counter(recorded.calls)))
    print("Sample",len(checked),"employers,",dict(calls),"simulated operations,",size*cfg.priority_ceiling,
          "maximum slots. Zero external requests.")
    return calls


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("archive",type=Path)
    args=parser.parse_args()
    settings,pool,_=archive(args.archive.resolve())
    for size in (5,10):
        simulate(settings.city,settings.persona,pool,size)
