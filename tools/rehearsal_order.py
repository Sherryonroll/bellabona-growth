"""Session-only research rehearsal. Never creates a database grant or dispatches a live job."""
import asyncio
from datetime import date
from time import monotonic
from typing import Literal
from uuid import uuid4

from fastapi import Request
from pydantic import Field

from app.campaign import Strict, CITIES
from app.core import Problem


class Plan(Strict):
    revision: str
    target: int = Field(ge=1,le=30)
    area: Literal["city","nearby"]
    coverage: Literal["site","extended"]
    allowance: int = Field(ge=1,le=60)


class Decision(Strict):
    revision: str
    ticket: str = Field(max_length=36)
    action: Literal["approve","cancel"]


class Order:
    def __init__(self, session, plan):
        from app.research import area_market, lead_permit
        session.verify(plan.revision)
        self.session=session
        self.plan=plan
        self.ticket=str(uuid4())
        c=session.campaign
        towns=list(area_market.market(c.city,25)) if plan.area=="nearby" else []
        from tools.municipalities import resolve
        if resolve(c.city)["city"]!=c.city or (plan.area=="nearby" and not towns):
            raise Problem(422,"area","Choose a supported city and prepared geography.")
        self.cfg=lead_permit.Config(city=c.city,persona=c.persona,commercial=True,provider="fixture",
            grant_id=self.ticket,scope="municipalities" if towns else "core",municipalities=towns,
            target=plan.target,limit=0,plan=lead_permit.ResearchPlan(mode="discover",allowance=plan.allowance,depth="basic"))
        self.expires=min(monotonic()+300,session.expires)
        self.phase="Review"
        self.rows=[]
        self.projections=[]
        self.units=0
        self.cost=2 if plan.coverage=="extended" else 1
        self.task=None

    def valid(self):
        return (self.session.campaign.revision==self.plan.revision and monotonic()<self.expires
                and getattr(self.session,"simulation",None) is self)

    def state(self):
        if self.phase in ("Review","Running") and not self.valid():
            self.phase="Expired"
        return dict(ticket=self.ticket,phase=self.phase,plan=self.plan.model_dump(),city=self.cfg.city,
                    buyer=self.cfg.persona,towns=self.cfg.municipalities,rows=self.rows,
                    estimate=self.cost*self.plan.target,used=self.units,live_credits=0)

    def approve(self):
        if self.phase!="Review" or not self.valid() or self.plan.allowance<self.cost*self.plan.target:
            raise Problem(409,"approval","Review a current plan with sufficient simulated allowance.")
        self.phase="Running"
        self.task=asyncio.create_task(self.run())

    def check(self):
        from app.research import lead_permit
        # This ephemeral capability is scoped to replay and has a zero real ceiling.
        cap=dict(provider="fixture",workspace=self.session.workspace,city=self.cfg.city,persona=self.cfg.persona,
                 active=self.valid(),closed=self.phase!="Running",id=self.ticket,ceiling=0,operations=["evidence-v2","replay"],
                 max_target=self.plan.target)
        if not lead_permit.allowed(cap,self.cfg,self.ticket,self.session.workspace,"replay"):
            raise Problem(403,"replay","Offline capability no longer active.")

    async def run(self):
        from app.research import lead_simulation,lead_facts,lead_rank
        try:
            self.check()
            pages=lead_simulation.fictional(self.cfg,date.today())
            # Exactly four self-contained synthetic pages per employer. No URL fetch.
            groups=[[next(pages) for _ in range(4)] for _ in range(self.plan.target)]
            provider=lead_simulation.Replay([p for group in groups for p in group],self.cfg)
            for group in groups:
                await asyncio.sleep(.40)
                self.check()
                seeds=[]
                for page in group[:self.cost]:
                    if provider.spent>=self.plan.allowance:
                        self.phase="Limit reached"
                        return
                    seeds.extend(provider.request({},"extract",{"urls":[page["url"]]}))
                    self.units=provider.spent
                host=seeds[0]["url"].split("/")[2]
                profile=dict(id=host,domain=host,name=seeds[0]["text"].split(" · ")[0],seeds=seeds)
                doc=await asyncio.to_thread(lead_facts.analyze,profile,self.cfg)
                self.check()
                r=lead_rank.project(profile,doc,self.cfg)
                self.projections.append(r)
                self.rows.append(dict(company=r["company"],score=r["score"],stage=r["stage"],
                     staff=r["fields"]["workforce"]["value"],address=r["fields"]["address"]["value"],
                     canteen=r["fields"]["canteen"]["value"],sources=[p["title"] for p in seeds]))
            self.phase="Completed"
        except asyncio.CancelledError:
            self.phase="Cancelled"
        except Problem:
            if self.phase=="Running":
                self.phase="Expired"
        except Exception:
            self.phase="Stopped"

    def cancel(self):
        if self.phase not in ("Review","Running","Cancelled"):
            raise Problem(409,"ended","This order has ended.")
        self.phase="Cancelled"
        if self.task:
            self.task.cancel()


def attach(app):
    @app.get("/api/v1/simulation")
    async def status(request:Request):
        session=request.state.session
        order=getattr(session,"simulation",None)
        return order.state() if order and order.plan.revision==session.campaign.revision else None

    @app.post("/api/v1/simulation/plan")
    async def plan(request:Request, body:Plan):
        session=request.state.session
        previous=getattr(session,"simulation",None)
        if previous and previous.valid() and previous.phase=="Running":
            raise Problem(409,"active","Cancel the remaining work before replacing this order.")
        session.simulation=Order(session,body)
        return session.simulation.state()

    @app.post("/api/v1/simulation/decision")
    async def decide(request:Request, body:Decision):
        session=request.state.session
        session.verify(body.revision)
        order=getattr(session,"simulation",None)
        if not order or order.ticket!=body.ticket or order.plan.revision!=body.revision:
            raise Problem(409,"stale","Review the current order first.")
        if body.action=="approve":
            order.approve()
        else:
            order.cancel()
        return order.state()

