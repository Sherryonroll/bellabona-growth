"""One grant, one operator workspace and one immutable research run. No browser grants."""
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from ..core import Problem
from ..campaign import Strict, Persona
from . import store, lead_pilot
from .provider import Gap


Sector=Literal["Technology","Services","Manufacturing","Finance","Healthcare","Logistics"]


class ResearchPlan(Strict):
    mode: Literal["discover","enrich"]
    source: str | None=None
    allowance: int = Field(ge=1,le=500)
    depth: Literal["basic","selective"]="selective"
    sectors: list[Sector]=Field(default_factory=list,max_length=6)
    buyers: list[Persona]=Field(default_factory=list,max_length=6)

    @model_validator(mode="after")
    def check_source(self):
        if (self.mode=="enrich")!=(self.source is not None) or (
                self.source is not None and str(UUID(self.source))!=self.source):
            raise ValueError("Check the enrichment source.")
        return self


class Config(store.Settings):
    plan: ResearchPlan | None = Field(default=None,exclude_if=lambda p:p is None)
    regional: bool = Field(default=False,exclude_if=lambda p:not p)
    program: Literal["A","B","C","D","E"] | None = Field(default=None,exclude_if=lambda p:p is None)
    engine: Literal[1] = 1
    provider: Literal["retained","fixture","tavily"]
    grant_id: str
    maximum: int | None = Field(default=None,ge=50,le=100000)
    pool_limit: int = Field(default=30,ge=1,le=180)
    sector: Literal["All","Technology","Services","Manufacturing","Finance","Healthcare","Logistics"]="All"
    exclude_agencies: bool=False
    limit: int = Field(default=0,ge=0,le=649)

    @model_validator(mode="after")
    def consistent(self):
        if self.regional:
            from .area_control import CAPS
            from .area_market import market
            towns=list(market(self.city,self.radius))
            if (self.program not in CAPS or self.provider!="tavily" or not self.plan
                or self.limit!=self.plan.allowance or self.limit!=CAPS[self.program]
                or self.scope!=("radius" if towns else "core") or self.municipalities!=towns
                or (self.program in ("B","C","D"))!=(self.plan.mode=="enrich")):
                raise ValueError("Check authorized regional plan and market.")
        elif self.program:
            from .lead_program import CAPS
            if (self.provider!="tavily" or self.limit!=CAPS[self.program] or not self.plan
                or self.plan.allowance!=self.limit or (self.program in ("C","D"))!=(self.plan.mode=="enrich")
                or self.city!=("Leipzig" if self.program=="E" else "Nuremberg")):
                raise ValueError("Check authorized stage, geography and budget.")
        elif self.plan and (self.provider=="tavily" or self.sector!="All"):
            raise ValueError("This research plan requires an offline order and the plan filters.")
        if not self.commercial or self.preview or self.maximum and self.maximum<self.minimum:
            raise ValueError("Check commercial settings")
        if self.pool_limit<self.target or str(UUID(self.grant_id))!=self.grant_id:
            raise ValueError("Check pool size and order")
        if (self.provider=="tavily")!=(self.limit>0):
            raise ValueError("Wrong provider or budget")
        return self


def installed(db):
    return bool(db.execute("select to_regclass('research.engine_grants') t").fetchone()["t"])


def permits(db,campaign):
    if not installed(db):
        return []
    rows=db.execute("""select g.id,g.provider,g.max_target,g.operations,g.expires,g.ceiling,g.reserve_floor
      from engine_grants g where ((g.city=%s and g.persona=%s)
      or ('evidence-v2'=any(g.operations) and g.provider in ('retained','fixture')
          and g.persona='*' and g.city in ('*',%s)))
      and not g.closed and g.expires>now()
      and not exists(select 1 from runs r where r.id=g.id)
      order by g.expires""",(campaign.city,campaign.persona,campaign.city)).fetchall()

    if store.DB!="bb_s82_stage":
        return rows
    if not lead_pilot.selected():
        offers=[]
        sources=None
        used=set()
        for row in rows:
            if row["provider"]=="tavily":
                continue
            if "evidence-v2" in row["operations"]:
                if row["provider"] in used:
                    continue
                used.add(row["provider"])
                if sources is None:
                    sources=db.execute("""select id,created,config->>'provider' provider,
                        (select count(*) from companies c where c.run=r.id) n from runs r
                        where config ? 'engine' and config->>'city'=%s and config->>'persona'=%s
                        and state in ('review','completed','partial') order by created desc limit 60""",
                        (campaign.city,campaign.persona)).fetchall()
                row=dict(row,operations=["replay","evidence-v2"],
                         sources=[s for s in sources if s["n"] and
                                  (s["provider"]=="fixture")== (row["provider"]=="fixture")])
            offers.append(row)
        return sorted(offers,key=lambda r:("evidence-v2" not in r["operations"],r["provider"]!="fixture"))
    state=lead_pilot.status(db,campaign)
    return [dict(r,operations=["search","extract","balance"]) for r in rows
            if state["ready"] and str(r["id"])==state["id"]]


def allowed(g,cfg,run,workspace,operation):
    if cfg.program:
        if cfg.regional:
            from .area_control import accepts
        else:
            from .lead_program import accepts
        return bool(g and operation in ("search","extract","balance") and str(run)==cfg.grant_id
                    and str(workspace)==str(g["workspace"]) and accepts(g,cfg))
    lab=bool(g and "evidence-v2" in g["operations"])
    if lab!=bool(cfg.plan):
        return False
    scope=bool(g and ((cfg.city,cfg.persona)==(g["city"],g["persona"]) or
        lab and store.DB=="bb_s82_stage" and g["city"] in ("*",cfg.city) and g["persona"]=="*"
        and operation=="replay" and cfg.provider!="tavily"))
    return bool(scope and (not lead_pilot.selected() or cfg.provider=="tavily") and not g["closed"] and g["active"] and str(run)==str(g["id"])==cfg.grant_id
        and str(g["workspace"])==str(workspace) and cfg.provider==g["provider"] and operation in g["operations"]
        and cfg.limit<=g["ceiling"] and cfg.target<=g["max_target"]
        and (cfg.provider!="tavily" or (g["reserve_floor"]>=100 and (store.DB=="bb_s3" or lead_pilot.accepts(g,cfg))))
        and (cfg.provider=="tavily" or store.DB=="bb_s82_stage"))


def get(db,run):
    g=db.execute("select *,expires>clock_timestamp() active from engine_grants where id=%s",(run,)).fetchone()

    if g and g["provider"]=="tavily" and store.DB=="bb_s82_stage":
        if "regional-8.2D" in g["operations"]:
            from .area_control import binding
            g["controlled"]=binding(db,run)
            return g
        from . import lead_program
        g["controlled"]=(lead_program.binding(db,run) if "city-8.2C" in g["operations"] else lead_pilot.binding(db,run))
    return g


def reuse_source(db,grant,cfg):
    """Offline replay requires a matching finished workspace source. Live reuse remains admin-bound."""
    if cfg.plan and cfg.plan.source:
        parent=UUID(cfg.plan.source)
        row=db.execute("""select config from runs where id=%s and workspace=%s and config ? 'engine'
            and state in ('review','completed','partial')""",(parent,grant["workspace"])).fetchone()
        if (not row or (row["config"]["provider"]=="fixture")!=(cfg.provider=="fixture")
                or any(row["config"].get(k)!=getattr(cfg,k) for k in
                       ("city","persona","scope","municipalities","radius"))):
            raise Gap("Use a finished source with matching workspace, geography and buyer.")
        return parent
    parents=[item[6:] for item in grant["operations"] if item.startswith("reuse=")]
    if not parents:
        return None
    if len(parents)!=1:
        raise Gap("Ambiguous reuse grant.")
    parent=UUID(parents[0])
    row=db.execute("""select config from runs where id=%s and workspace=%s and state in ('review','completed','partial')
                   and config ? 'engine' and created>now()-interval '7 days'""",(parent,grant["workspace"])).fetchone()
    dimensions=("provider","engine","city","persona","scope","municipalities","radius","sector","exclude_agencies")
    if not row or any(row["config"].get(k)!=getattr(cfg,k) for k in dimensions):
        raise Gap("Source run unavailable or outside this order's scope.")
    return parent


def launch(workspace,campaign,cfg,request):
    if (cfg.city,cfg.persona)!=(campaign.city,campaign.persona):
        raise Problem(409,"campaign","Select the current city and buyer first.")
    run=UUID(cfg.grant_id)
    with store.tx(workspace) as db:
        db.execute("select pg_advisory_xact_lock(hashtext(%s))",(str(workspace),))
        old=db.execute("select * from runs where request=%s or id=%s",(request,run)).fetchall()
        if old:
            if len(old)==1 and old[0]["request"]==request and old[0]["config"]==cfg.model_dump() and old[0]["revision"]==campaign.revision:
                return old[0]["id"]
            raise Problem(409,"replay","Order already used. Select its saved results.")
        op="search" if cfg.provider=="tavily" else "replay"
        if not installed(db) or not allowed(get(db,run),cfg,run,workspace,op):
            raise Problem(403,"closed","No matching research authorization. Nothing was started.")
        try:
            reuse_source(db,get(db,run),cfg)
        except (Gap,ValueError):
            raise Problem(403,"closed","No matching reuse order.") from None
        active=db.execute("select config from runs where state in ('queued','running','paused')").fetchall()
        if len(active)>=3 or any((r["config"].get("city"),r["config"].get("persona"))==(cfg.city,cfg.persona) for r in active):
            raise Problem(409,"busy","Finish the existing research before starting again.")
        db.execute("""insert into runs(id,workspace,campaign,revision,request,config) values(%s,%s,%s,%s,%s,%s)""",
            (run,workspace,campaign.run,campaign.revision,request,store.Jsonb(cfg.model_dump())))
        db.execute("insert into jobs(workspace,run,unit) values(%s,%s,'discover')",(workspace,run))
    return run


def check(db,job,operation):
    cfg=Config.model_validate(job["config"])
    g=get(db,job["run"])
    if not allowed(g,cfg,job["run"],job["workspace"],operation):
        raise Gap("Order expired, closed or outside its scope.")
    if not db.execute("select 1 from runs where workspace=%s and id=%s and config=%s",
                      (job["workspace"],job["run"],store.Jsonb(job["config"]))).fetchone():
        raise Gap("Run configuration changed.")
    return g


def ticket(db,job,endpoint):
    g=check(db,job,endpoint)
    if g["provider"]!="tavily" or "balance" not in g["operations"]:
        raise Gap("No live allocation.")
    if db.execute("""select 1 from usage where run=%s and status not in ('ok','limited')""",
                  (job["run"],)).fetchone():
        raise Gap("Review earlier reservations before continuing.")
    units=job["charge"] if job["config"].get("program") else 1
    if units not in (1,2):
        raise Gap("Untrusted operation amount.")
    if not db.execute("""update engine_grants set reserved=reserved+%s
        where id=%s and not closed and expires>clock_timestamp() and reserved+%s<=least(ceiling,%s)""",
        (units,job["run"],units,job["config"]["limit"])).rowcount:
        raise Gap("Authorized capacity exhausted. Saved evidence retained.")


def check_live(provider,job,endpoint,body=None):
    staged=store.DB=="bb_s82_stage"
    if ((store.DB!="bb_s3" and not (staged and getattr(provider,"controlled",None)==lead_pilot.selected()
            and lead_pilot.selected()==job["run"])) or not provider.metered or not job.get("operator_run")
            or provider.pilot_run!=job["run"] or job["config"]["provider"]!="tavily"
            or endpoint not in ("search","extract")):
        raise Gap("No bound metered worker.")
    with store.tx(job["workspace"],worker=True) as db:
        store.guard(db,job)
        g=check(db,job,endpoint)
        if staged:
            if job["config"].get("program"):
                if job['config'].get('regional'):
                    from .area_control import constrain
                else:
                    from .lead_program import constrain
                return constrain(provider,job,g,endpoint,body)
            return lead_pilot.constrain(db,g,job,body)


def can_spend_one(balance,unresolved,floor):
    return (type(balance) is int and 0<=balance<=1000 and type(unresolved) is int and unresolved>=0
            and type(floor) is int and floor>=100 and balance-unresolved-1>=floor)


def before_dispatch(provider,job,endpoint,reservation,body=None):
    # Called after a successful reservation, never on a cache hit. Single worker lane.
    check_live(provider,job,endpoint)
    with store.tx(job["workspace"],worker=True) as db:
        g=check(db,job,endpoint)
        if "balance" not in g["operations"]:
            raise Gap("Balance check not authorized.")
        unresolved=db.execute("""select count(*) n from usage where status='uncertain' and id<>%s""",
                              (reservation,)).fetchone()["n"]
        if db.execute("""select 1 from usage where run=%s and id<>%s and status in ('uncertain','denied')""",
                      (job["run"],reservation)).fetchone():
            raise Gap("Reconcile unresolved usage before continuing.")
    if store.DB=="bb_s82_stage":
        if job["config"].get("program"):
            if job['config'].get('regional'):
                from .area_control import dispatch
            else:
                from .lead_program import dispatch
            return dispatch(provider,job,reservation,body)
        from .lead_retry import authorize_ticket
        return authorize_ticket(provider,job,endpoint,reservation,body)
    if not can_spend_one(provider.balance(),unresolved,g["reserve_floor"]):
        raise Gap("Protected free balance reached.")
    check_live(provider,job,endpoint)
