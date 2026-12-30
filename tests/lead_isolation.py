"""Explicit offline integration check. Run as a module, never against an operational database."""
from tools.lead_console import offline
offline()

import asyncio
from uuid import UUID,uuid4
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.campaign import Campaign,Session
from app.core import Problem
from app.outreach import portfolio,studio
from app.research import api, lead_permit, lead_worker, lead_view, store
from app.research.provider import Gap
from tools.lead_demo import admin, prepare, records, require_stage

require_stage()


def order(city="Leipzig",persona="Office Manager",ws=None,hours=1):
    session=Session(campaign=Campaign(city=city,persona=persona), workspace=str(ws or uuid4()))
    camp=session.campaign
    grant=prepare(session.workspace,camp,"fixture",records(city),hours)
    cfg=lead_permit.Config(grant_id=str(grant),provider="fixture",city=city,persona=persona,commercial=True,target=4)
    return session,cfg,grant


def launch(s,cfg,request=None):
    return lead_permit.launch(s.workspace,s.campaign,cfg,request or uuid4())


def deny(fn):
    with pytest.raises(Problem) as exc:
        fn()
    assert exc.value.status in (403,404,409)


def finish(run):
    while lead_worker.step(run):
        pass


def read(s,run):
    return api.read(s.workspace,s.campaign,run)


def test_scopes_and_replay():
    s,cfg,run=order()
    other=Session(workspace=str(uuid4()),campaign=s.campaign)
    deny(lambda:launch(other,cfg))
    for wrong in [dict(city="Bremen"),dict(persona="Finance / CFO"),dict(provider="retained"),
                  dict(grant_id=str(uuid4()))]:
        deny(lambda:launch(s,cfg.model_copy(update=wrong)))
    past,expired,_=order(hours=-1)
    deny(lambda:launch(past,expired))
    request=uuid4()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(lambda _:launch(s,cfg,request),range(2)))==[run,run]
    deny(lambda:launch(s,cfg))
    deny(lambda:launch(s,cfg.model_copy(update={"minimum":150}),request))
    assert not read(other,run)["run"]
    assert store.claim(only=run) is None
    with admin() as db:
        db.execute("update engine_grants set closed=true where id=%s",(run,))
    finish(run)
    assert read(s,run)["run"]["state"]=="partial"
    assert not read(s,run)["engine"]["rows"]


def test_cancel_and_restart():
    s,cfg,run=order()
    launch(s,cfg)
    old=store.claim(only=run,engine=True)
    store.control(s.workspace,run,"pause")
    assert not lead_worker.step(run)
    with pytest.raises(store.Stale):
        store.finish(old,"completed")
    store.control(s.workspace,run,"resume")
    assert lead_worker.step(run)
    abandoned=store.claim(only=run,engine=True)
    with admin() as db:
        db.execute("update jobs set expires=now()-interval '1 minute' where id=%s",(abandoned["id"],))
    # A new worker claims the expired lease, while a late writer cannot advance it.
    other=store.claim(only=run,engine=True)
    assert other["token"]!=abandoned["token"] and other["id"]==abandoned["id"]
    lead_worker.process(other)
    with pytest.raises(store.Stale):
        store.finish(abandoned,"completed")
    store.control(s.workspace,run,"cancel")
    assert not lead_worker.step(run)
    data=read(s,run)
    assert data["run"]["state"]=="cancelled"
    assert len(data["engine"]["rows"])==4
    assert len([r for r in data["engine"]["rows"] if r["local"]])==1
    deny(lambda:lead_view.review(s.workspace,s.campaign,run,data["ranking"]["revision"]))


def test_handoff():
    s,cfg,run=order("Bremen")
    launch(s,cfg)
    finish(run)
    data=read(s,run)
    rows=data["engine"]["rows"]
    assert len(rows)==len(set(r["id"] for r in rows))==4
    assert sum(r["complete"] for r in rows)==2 and sum(bool(r["current"]) for r in rows)==2
    assert all(not r["qualified"] and not r["approved"] for r in rows)
    digest=data["ranking"]["revision"]
    deny(lambda:portfolio.load(s))
    deny(lambda:lead_view.review(s.workspace,s.campaign,run,"0"*64))
    for _ in range(2):
        lead_view.review(s.workspace,s.campaign,run,digest)
    source=portfolio.load(s)
    assert len(source["records"])==4 and not source["send_allowed"] and source["synthetic"]
    def command(p,session=s):
        return studio.Command(key=uuid4().hex,source=p["source"],revision=session.campaign.revision,
            company=p["records"][0]["id"],version=0,action="generate",offline=True)
    cmd=command(source)
    version=asyncio.run(studio.execute(s,cmd,None))
    assert version==asyncio.run(studio.execute(s,cmd,None))==1
    draft=studio.read(source,s)["records"][0]
    assert len(draft["messages"])==6 and draft["approval"] is None
    for city,persona in [("Leipzig",cfg.persona),(cfg.city,"Finance / CFO")]:
        switched=Session(workspace=s.workspace,campaign=Campaign(city=city,persona=persona))
        assert not read(switched,run)["run"]
        deny(lambda:portfolio.load(switched))
    newer,newcfg,newrun=order(cfg.city,ws=s.workspace)
    launch(newer,newcfg.model_copy(update={"minimum":100}))
    deny(lambda:portfolio.load(s))
    finish(newrun)
    data=read(newer,newrun)
    lead_view.review(newer.workspace,newer.campaign,newrun,data["ranking"]["revision"])
    changed=portfolio.load(newer)
    assert changed["source"]!=source["source"]
    deny(lambda:asyncio.run(studio.execute(s,cmd,None)))
    assert studio.read(changed,newer)['records'][0]['status']=='Needs review'
    assert asyncio.run(studio.execute(newer,command(changed,newer),None))==1
    assert studio.read(source,s)["records"][0]["messages"]==draft["messages"]
    assert not any(x.get("approval") for x in studio.read(changed,newer)["records"])


def test_approved_reuse():
    s,cfg,run=order()
    launch(s,cfg)
    finish(run)
    other,foreign,bad=order()
    newer,newcfg,next_run=order(ws=s.workspace)
    with admin() as db:
        db.execute("""update engine_grants set operations=array_append(operations,%s)
                      where id in (%s,%s)""",("reuse="+str(run),bad,next_run))
    deny(lambda:launch(other,foreign))
    deny(lambda:launch(newer,newcfg.model_copy(update={"scope":"radius"})))
    launch(newer,newcfg)
    finish(next_run)
    data=read(newer,next_run)
    assert len(data["engine"]["rows"])==1
    row=data["engine"]["rows"][0]
    assert row["missing"]==["canteen"] and "known pages" not in row["attempted"]
    assert row["local"] and not row["approved"]
    assert not data["engine"]["reviewed"] and data["run"]["state"]=="partial"


def test_exhaustion():
    s,cfg,run=order()
    launch(s,cfg)
    job=store.claim(only=run,engine=True)
    assert job
    with store.tx(s.workspace,worker=True) as db:
        grant=lead_permit.check(db,job,"replay")
        assert grant["ceiling"]==grant["reserved"]==0
        with pytest.raises(Gap):
            lead_permit.ticket(db,job,"search")
        assert not db.execute("select 1 from usage where run=%s",(run,)).fetchall()
    store.control(s.workspace,run,"cancel")


def protected_history():
    with admin() as db:
        db.execute("set transaction read only")
        snapshot=db.execute("""select count(*),coalesce(sum(measured),0),
            md5(string_agg(md5(row_to_json(u)::text),'' order by id)) from research.usage u""").fetchone()
        held=db.execute("select coalesce(sum(reserved),0) from research.engine_grants").fetchone()[0]
        assert (snapshot[0],snapshot[1],held) in ((0,0,0),(22,18,22))
        assert not db.execute("select 1 from engine_grants where provider='tavily' and not closed").fetchone()
        return snapshot,held


if __name__=="__main__":
    before=protected_history()
    for case in (test_scopes_and_replay,test_cancel_and_restart,test_handoff,test_approved_reuse,test_exhaustion):
        case()
        print(case.__name__,"passed",flush=True)
    assert protected_history()==before
    print("Isolated ledger unchanged. No new reservations.")
