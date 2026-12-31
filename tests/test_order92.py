import asyncio
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.campaign import Session,Change,Campaign
from app.core import Problem
from app.research import store,lead_permit
from tools.rehearsal_order import Order,Plan
from tools.unified import area,permitted


def setup_order(city="Hamburg",**changes):
    session=Session(campaign=Campaign(city=city,persona="Office Manager"))
    plan=Plan(**(dict(revision=session.campaign.revision,area="city",coverage="site",
                      target=3,allowance=4)|changes))
    session.simulation=Order(session,plan)
    return session,session.simulation


def test_authority_is_replay_only(monkeypatch):
    monkeypatch.setattr(store,"DB","bb_s82_stage")
    session,order=setup_order()
    assert order.cfg.provider=="fixture" and order.cfg.limit==0
    assert order.state()["live_credits"]==0 and order.task is None
    with pytest.raises(ValidationError):
        setup_order(provider="tavily")
    with pytest.raises(Problem):
        setup_order(area="nearby")
    with pytest.raises(Problem):
        setup_order("Fictional town")
    setup_order("Bremen")
    for path in ["research/engine","research/permits","simulation/grant","simulation/live"]:
        url="/api/v1/"+path
        assert not permitted("POST",url,area(url,False))
    session.update(Change(city="Berlin",persona="Finance / CFO",revision=order.plan.revision))
    with pytest.raises(Problem):
        order.approve()
    assert order.state()["phase"]=="Expired"
    assert not lead_permit.can_spend_one(101,1,100)


def test_quota_and_replay(monkeypatch):
    monkeypatch.setattr(store,"DB","bb_s82_stage")
    monkeypatch.delenv('BB_CONTROLLED_ORDER',raising=False)
    async def check():
        _,small=setup_order(allowance=2)
        with pytest.raises(Problem):
            small.approve()
        assert small.task is None
        _,order=setup_order()
        order.approve()
        with pytest.raises(Problem):
            order.approve()
        await asyncio.sleep(.65)
        order.cancel()
        used=order.units
        await asyncio.sleep(.5)
        assert order.phase=="Cancelled" and 0<used==order.units<3
        assert len(order.rows)<=used
        with pytest.raises(Problem):
            order.approve()
    asyncio.run(check())


def test_retry_disputed_labels_only():
    from app.intelligence import Intelligence
    from app.evidence import Analysis,Classification,scenarios
    from app.ollama import Inference
    class Adjacent:
        def __init__(self):
            self.calls=[]
        async def infer(self,items):
            self.calls.append(len(items))
            observations=[x.observation for x in items]
            if len(self.calls)==1:
                observations[1]=observations[1].model_copy(update={"kind":"hiring"})
            return Inference(Classification(observations=observations),0,1,"warm")
    async def check():
        s=Session()
        provider=Adjacent()
        request=Analysis(text=scenarios(s.campaign.city)[0]["text"],submission=str(uuid4()),revision=s.campaign.revision)
        r=await Intelligence(provider).analyse(s,request,lambda:asyncio.sleep(0,result=False))
        assert provider.calls==[3,1]
        assert r["result"].employee_benefits and r["result"].employee_count_on_site==180
        assert r["timing"]["attempts"]==2
    asyncio.run(check())

