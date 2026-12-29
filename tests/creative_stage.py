"""Explicit staging exercise, no other workers on bb_s8_stage. Synthetic variants only."""
import csv
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app.core import Problem
from app.creative.catalog import Batch, TREATMENTS, PLACEMENTS
from app.creative.store import Store
from app.creative.worker import claim, recover, render
from app.creative.api import checked


def seed():
    path=Path("private/bb_s8_stage/briefs.csv")
    if path.exists():
        return
    with path.open("x",encoding="utf-8",newline="") as out:
        writer=csv.writer(out)
        writer.writerow("brief_id city persona angle hook_de format primary_placement cta_de".split())
        for i in range(10):
            angle = TREATMENTS[i][0] if i<3 else "Study "+str(i)
            for fmt,channel in PLACEMENTS.items():
                hook = "Ich bin raus." if fmt=="Video" else "Was kostet die Mittagspause?"
                writer.writerow([f"TST-{i:02}-{fmt[0]}","Nürnberg","Finance Manager",angle,
                                hook,fmt,channel,"Teamlunch planen"])


def conflict(fn):
    try:
        fn()
        raise AssertionError("Expected a rejection")
    except Problem as ex:
        assert ex.status in (404,409)


def main():
    seed()
    store=Store(True)
    store.workspace=uuid4()
    key=uuid4()
    pair=Batch(key=key,items=store.briefs[:2])
    store.submit(pair)
    store.submit(pair)
    assert len(store.jobs(key))==2
    conflict(lambda:store.submit(Batch(key=key,items=pair.items[:1])))
    other=Store(True)
    conflict(lambda:other.jobs(key))
    # Worker interrupted after claim. The replacement recovers the first unit.
    assert claim(store)["attempt"]==1
    assert [(r["state"],r["attempt"]) for r in store.jobs(key)]==[("running",1),("queued",0)]
    recover(store)
    first=claim(store)
    assert first["slot"]==0 and first["attempt"]==2
    assert [(r["state"],r["attempt"]) for r in store.jobs(key)]==[("running",2),("queued",0)]
    render(store,first)
    second=claim(store)
    assert second["attempt"]==1 and second["slot"]==1
    with patch("app.creative.worker.environment",side_effect=OSError):
        render(store,second)
    one,two=store.jobs(key)
    assert one["state"]=="passed" and two["state"]=="failed"
    original=checked(store,one,"1.png")
    conflict(lambda:store.retry(key,0))
    store.retry(key,1)
    render(store,claim(store))
    again,retried=store.jobs(key)
    assert again==one and checked(store,again,"1.png")==original
    assert retried["attempt"]==2 and retried["state"]=="passed"
    file=store.directory(again)/"1.png"
    file.write_bytes(b"synthetic stale file")
    conflict(lambda:checked(store,again,"1.png"))
    file.write_bytes(original)
    # A content change never inherits an earlier decision.
    with store.connect() as db:
        db.execute("update jobs set decision='approved' where batch=%s and slot=0",(key,))
    version=Batch(key=uuid4(),items=[pair.items[0].model_copy(update={"hook":"Was kostet der Dienstag?"})])
    store.submit(version)
    assert store.jobs(version.key)[0]["decision"]=="pending"
    assert store.jobs(version.key)[0]["item"]["revision"]!=one["item"]["revision"]
    render(store,claim(store))
    assert store.jobs(version.key)[0]["state"]=="passed"
    overflow=Batch(key=uuid4(),items=[pair.items[0].model_copy(update={"hook":"Was "+"W"*36+"?"})])
    store.submit(overflow)
    render(store,claim(store))
    failed=store.jobs(overflow.key)[0]
    assert failed["state"]=="failed" and "fit" in failed["error"]
    store.submit(Batch(key=uuid4(),items=pair.items[:1]))
    conflict(lambda:store.submit(Batch(key=uuid4(),items=pair.items)))
    def changed(text):
        return Batch(key=uuid4(),items=[b.model_copy(update={"hook":text}) for b in pair.items])
    store.submit(changed("Wer hat Hunger?"))
    store.submit(changed("Noch eine Runde?"))
    conflict(lambda:store.submit(changed("Wie viele sind dabei?")))
    print("S8 staging passed: replay, conflict, RLS, recovery, failure isolation, retry, tamper, stale approval, queue limit")


if __name__=="__main__":
    main()
