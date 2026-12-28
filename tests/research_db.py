"""Synthetic integration checks in bb_s3_stage only. Run sequentially with no staging worker."""
import os
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor

if __name__ == "__main__":
    os.environ["BB_RESEARCH_STAGE"] = "1"

from app.research import store as s


def exercise():
    assert s.DB == "bb_s3_stage"
    ws, other, request = uuid4(), uuid4(), uuid4()
    cfg = s.Settings(city="Nürnberg", persona="Office Manager")
    def submit(_):
        return s.start(ws,"alpha","rev",cfg,request)
    with ThreadPoolExecutor(4) as pool:
        ids = list(pool.map(submit,range(6)))
    assert len(set(ids)) == 1
    run = ids[0]
    with s.tx(other) as db:
        assert not db.execute("select 1 from runs where id=%s",(run,)).fetchone()
    with ThreadPoolExecutor(2) as pool:
        jobs = list(pool.map(lambda _:s.claim(),range(2)))
    assert jobs.count(None)==1
    first = next(filter(None,jobs))
    assert first["run"]==run
    with s.tx(worker=True) as db:
        db.execute("update jobs set expires=now()-interval '1 second' where id=%s",(first["id"],))
    reclaimed=s.claim()
    try:
        s.finish(first,"completed")
        raise AssertionError("stale worker committed")
    except s.Stale:
        pass
    s.finish(reclaimed,"completed",profiles=[{"id":"test.example"}]*2)
    s.control(ws,run,"pause")
    assert s.claim() is None
    s.control(ws,run,"resume")
    job=s.claim()
    s.finish(job,"review",document={"fixture":True})
    with s.tx(ws) as db:
        assert db.execute("select state from runs where id=%s",(run,)).fetchone()["state"]=="review"
        assert len(db.execute("select * from snapshots").fetchall())==1
        assert not db.execute("select has_table_privilege('research.budget','update') allowed").fetchone()["allowed"]
    with s.tx(other) as db:
        assert not db.execute("select * from snapshots where run=%s",(run,)).fetchall()
    # Force competing reservations against one remaining staging credit.
    from app.research.provider import reserve,Gap
    with s.tx(worker=True) as db:
        db.execute("update budget set ceiling=30,reserved=29,blocked_until=null")
    runs=[s.start(w,"other","two",cfg,uuid4()) for w in (ws,other)]
    jobs=[s.claim(),s.claim()]
    def compete(job):
        try:
            return reserve(job,"search","synthetic") is not None
        except Gap:
            return False
    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(compete,jobs))==1
    for w,r in zip((ws,other),runs):
        s.control(w,r,"cancel")
    for j in jobs:
        try:
            s.finish(j,"completed")
            raise AssertionError("cancelled work committed")
        except s.Stale:
            pass
    with s.tx(worker=True) as db:
        db.execute("update budget set reserved=0")
    print("PASS restricted identity, snapshot isolation, competing reservations and cancelled commit")
    print("PASS concurrent replay, isolation, lease expiry, stale commit, deduplication, pause and recovery")


if __name__=="__main__":
    exercise()
