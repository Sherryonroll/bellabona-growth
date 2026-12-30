"""Short local transactions. No connection is held while doing research."""
import os
from contextlib import contextmanager
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import Field, model_validator
from typing import Literal

from ..campaign import Selection
from ..core import Problem, ROOT

DB = "bb_s3_stage" if os.environ.get("BB_RESEARCH_STAGE") == "1" else "bb_s3"
if os.environ.get("BB_RECOVERY_STAGE")=="1":
    DB="bb_s82_stage"
PORT = 54329 if DB=="bb_s82_stage" else 54322
PRIVATE = ROOT.parent / "private" / DB


from .prospect import WEIGHTS


class Settings(Selection):
    prospect_weights: dict[str,int] = Field(default_factory=lambda:dict(WEIGHTS))
    scope: Literal["core","municipalities","radius"]="core"
    municipalities: list[str]=Field(default_factory=list,max_length=24)
    commercial: bool = False
    weights: dict[str,int] = Field(default_factory=lambda:dict(need=25,demand=25,support=15,timing=15,buyer=10,overlap=10))
    radius: int = Field(default=25, ge=1, le=100)
    minimum: int = Field(default=50, ge=1, le=100000)
    target: int = Field(default=10, ge=1, le=60)
    locale: Literal["de+en", "de", "en"] = "de+en"
    hiring_days: int = Field(default=60, ge=1, le=180)
    move_days: int = Field(default=365, ge=1, le=730)
    domain_delay: int = Field(default=2, ge=1, le=60)
    version: Literal[1] = 1
    preview: bool = False
    discovery_requests: int=Field(default=10,ge=1,le=20)
    resolution_requests: int=Field(default=2,ge=0,le=10)
    priority_ceiling: int=Field(default=5,ge=1,le=8)
    standard_ceiling: int=Field(default=2,ge=1,le=5)
    channel_weights: dict[str,int]=Field(default_factory=lambda:dict(workforce=40,signals=30,regional=20,geographic=10))

    @model_validator(mode="after")
    def check_allocation(self):
        import re
        if (set(self.prospect_weights)!=set(WEIGHTS) or min(self.prospect_weights.values())<0
                or sum(self.prospect_weights.values())!=100 or any(not re.fullmatch(r"[^\W\d_][^\W\d_ .-]*(?:[ .-][^\W\d_]+)*",v)
                or len(v)>60 for v in self.municipalities)):
            raise ValueError("Check prospect weights or municipality names")
        if not self.commercial and (self.target>15 or self.resolution_requests>4):
            raise ValueError("Legacy research limits exceeded")
        if (set(self.weights)!={"need","demand","support","timing","buyer","overlap"}
                or min(self.weights.values())<0 or sum(self.weights.values())!=100
                or (self.commercial and self.minimum<50)):
            raise ValueError("Check commercial weights and local minimum")
        if (set(self.channel_weights)!={"workforce","signals","regional","geographic"}
                or sum(self.channel_weights.values())!=100 or min(self.channel_weights.values())<0
                or self.standard_ceiling>self.priority_ceiling):
            raise ValueError("Check channel allocation and request limits")
        return self


@contextmanager
def tx(workspace=None, *, worker=False):
    role = "worker" if worker else "reader"
    with psycopg.connect(host="127.0.0.1", port=PORT, dbname=DB, user=f"{DB}_{role}",
                         password=(PRIVATE / role).read_text(), connect_timeout=3,
                         options="-c search_path=research,pg_catalog -c statement_timeout=5000 -c timezone=UTC",
                         row_factory=dict_row) as db:
        if workspace:
            db.execute("select set_config('app.workspace',%s,true)", (str(UUID(str(workspace))),))
        yield db


def start(ws, campaign, revision, config, request):
    with tx(ws) as db:
        db.execute("select pg_advisory_xact_lock(hashtext(%s))", (str(ws),))
        old = db.execute("select * from runs where request=%s", (request,)).fetchone()
        if old:
            if (Settings.model_validate(old["config"])!=config or old["campaign"]!=campaign
                    or old["revision"]!=revision):
                raise Problem(409, "replay", "Use a fresh request for changed inputs.")
            return old["id"]
        active = db.execute("select * from runs where state in ('queued','running','paused')").fetchall()
        for row in active:
            previous=Settings.model_validate({k:v for k,v in row["config"].items() if k in Settings.model_fields})
            if row["campaign"] == campaign or (previous.city,previous.persona)==(config.city,config.persona):
                if previous==config and row["revision"]==revision:
                    return row["id"]
                raise Problem(409, "busy", "Finish or cancel the previous research first.")
        if len(active) >= 3:
            raise Problem(429, "queue", "Three active runs. Finish one before starting another.")
        run = db.execute("""insert into runs(workspace,request,campaign,revision,config)
            values(%s,%s,%s,%s,%s) returning id""",
            (ws, request, campaign, revision, Jsonb(config.model_dump()))).fetchone()["id"]
        db.execute("insert into jobs(workspace,run,unit) values(%s,%s,'discover')", (ws, run))
        return run


def claim(first=None,only=None,*,engine=False,live=False):
    with tx(worker=True) as db:
        if db.execute("select 1 from budget where blocked_until>now()").fetchone():
            return None
        job = db.execute("""select j.*,r.config from jobs j join runs r on j.run=r.id
            where (r.config ? 'engine')=%s and (%s or r.config->>'provider' is distinct from 'tavily')
            and r.state in ('queued','running') and j.due<=now() and
            (%s::uuid is null or j.run=%s) and (%s::int is null or (select count(*) from jobs p where p.run=j.run and p.id<j.id)<=%s) and
            (j.state='queued' or (j.state='running' and j.expires<now()))
            order by j.due,j.id limit 1 for update of r,j skip locked""",(engine,live,only,only,first,first)).fetchone()
        if job:
            job["token"] = uuid4()
            job["attempts"] += 1
            db.execute("update runs set state='running' where id=%s", (job["run"],))
            db.execute("""update jobs set state='running',attempts=attempts+1,token=%s,
                       expires=now()+interval '90 seconds' where id=%s""", (job["token"], job["id"]))
        return job


class Stale(Exception):
    pass


def guard(db, job, heartbeat=False):
    row = db.execute("""select r.state from runs r join jobs j on j.run=r.id
        where j.id=%s and j.token=%s and j.state='running' and j.expires>now()
        and r.state='running' for update of r,j""", (job["id"], job["token"])).fetchone()
    if not row:
        raise Stale()
    if heartbeat:
        db.execute("update jobs set expires=now()+interval '90 seconds' where id=%s", (job["id"],))


def finish(job, state, message="", *, profiles=(), document=None, delay=0):
    ws, run = job["workspace"], job["run"]
    with tx(ws, worker=True) as db:
        guard(db, job)
        if "screening" in job:
            db.execute("update runs set screening=%s where id=%s",(Jsonb(job["screening"]),run))
        for profile in profiles:
            args = (ws, run, profile["id"])
            db.execute("insert into companies values(%s,%s,%s,%s) on conflict do nothing",
                       (*args, Jsonb(profile)))
            if not job["config"].get("preview"):
                db.execute("insert into jobs(workspace,run,unit) values(%s,%s,%s) on conflict do nothing", args)
        if document is not None:
            db.execute("""insert into snapshots(workspace,run,identity,document,edition)
                select %s,%s,%s,%s,coalesce(max(edition),0)+1 from snapshots where run=%s and identity=%s""",
                       (ws, run, job["unit"], Jsonb(document),run,job["unit"]))
        db.execute("""update jobs set state=%s,token=null,message=%s,due=now()+%s*interval '1 second'
            where id=%s""", (state, message, delay, job["id"]))
        statuses = {r["state"] for r in db.execute("select state from jobs where run=%s", (run,))}
        if not statuses & {"queued", "running"}:
            end = ("failed" if statuses == {"failed"} else "partial" if statuses & {"failed","partial"}
                   else "review" if "review" in statuses else "completed")
            db.execute("update runs set state=%s where id=%s", (end, run))
            if document is not None and job["config"].get("commercial") and document.get("extraction"):
                from .review_queue import publish
                publish(db,ws,run,Settings.model_validate(job["config"]))


def control(ws, run, action):
    with tx(ws) as db:
        row = db.execute("select state from runs where id=%s for update", (run,)).fetchone()
        allowed = {"pause": ("running","queued"), "resume": ("paused",), "cancel": ("running","paused","queued")}
        if not row or row["state"] not in allowed[action]:
            raise Problem(409, "changed", "Refresh this run before retrying.")
        state = {"pause":"paused","resume":"queued","cancel":"cancelled"}[action]
        db.execute("update runs set state=%s where id=%s", (state, run))
        db.execute("""update jobs set token=null,state=%s where run=%s and state in ('running','queued')""",
                   ("cancelled" if action=="cancel" else "queued", run))
