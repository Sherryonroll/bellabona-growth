"""One private assessment workspace. No model or campaign session dependency."""
import asyncio
import os
import re
from urllib.parse import urlsplit
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Request
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

from .core import Problem

router = APIRouter(prefix="/api/v1/crm")
Stage = Literal["Pending", "In review", "Completed"]
limit = asyncio.Semaphore(4)


class Filter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    search: str = Field("", max_length=100)
    city: str = Field("", max_length=64)
    stage: Stage | None = None
    page: int = Field(0, ge=0, le=5000)


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task: UUID
    expected: Stage
    target: Stage


def connection():
    hosted = os.getenv("BB_OPERATOR_URL")
    if hosted is None:
        from .demo_paths import resource
        local = (resource("fix2") / "operator").read_text().strip()
        if not re.fullmatch(r"postgresql://bb_operator:[0-9a-f]{64}@127[.]0[.]0[.]1:54322/postgres", local):
            raise ValueError("Invalid local configuration")
        return {"conninfo": local, "options": "-c statement_timeout=4000"}
    url = urlsplit(hosted)
    if (url.scheme != "postgresql" or url.username != "bb_operator.exampleprojectrefabc"
            or not url.password or url.port != 5432 or url.path != "/postgres"
            or not re.fullmatch(r"aws-\d+-eu-west-1[.]pooler[.]supabase[.]com", url.hostname or "")
            or url.query != "sslmode=verify-full" or url.fragment):
        raise ValueError("Invalid hosted configuration")
    return {"conninfo": hosted, "sslmode": "verify-full", "sslrootcert": "system", "gssencmode": "disable"}


def execute(sql, params):
    with psycopg.connect(**connection(), row_factory=dict_row, connect_timeout=3,
                         prepare_threshold=None) as db:
        return db.execute(sql, params).fetchall()


async def query(sql, params):
    try:
        async with asyncio.timeout(7), limit:
            return await asyncio.to_thread(execute, sql, params)
    except (OSError, psycopg.Error, ValueError):
        raise Problem(503, "storage", "CRM unavailable. Check storage and retry.") from None


def listing(filters: Filter):
    sql="""
        with matches as (
          select e.receipt,e.created,t.stage
          from crm.enquiry e join crm.task t using(receipt)
          join crm.contact p on p.id=e.contact_id join crm.site s on s.id=p.site_id
          join crm.company c on c.id=s.company_id
          where strpos(lower(c.company||' '||p.person||' '||p.email||' '||e.receipt),lower(%s))>0
            and strpos(lower(s.city),lower(%s))>0 and t.stage=coalesce(%s::crm.stage,t.stage)
        ), summary as (
          select count(*) as total,count(*) filter(where stage='Pending') as pending,
                 count(*) filter(where stage='In review') as reviewing,
                 count(*) filter(where stage='Completed') as completed from matches
        ), batch as (select * from matches order by created desc,receipt limit 11 offset %s)
        select to_jsonb(summary) as counts,e.receipt,e.created,e.plan,e.estimate,e.attribution,e.version,e.demo,
               c.company,s.city,s.people,p.person,p.email,t.id as task,t.stage,t.title,t.assigned_to,t.due,
               (select jsonb_agg(a order by a.created) from
                  (select stage,created from crm.activity where task_id=t.id order by created desc limit 10) a) history
        from summary left join batch on true left join crm.enquiry e using(receipt)
        left join crm.task t using(receipt) left join crm.contact p on p.id=e.contact_id
        left join crm.site s on s.id=p.site_id left join crm.company c on c.id=s.company_id
        order by e.created desc,e.receipt
    """
    search = filters.search.strip()
    if re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}",search):
        sql=sql.replace("strpos(lower(c.company||' '||p.person||' '||p.email||' '||e.receipt),lower(%s))>0",
                        "e.receipt=%s::uuid")
    return sql, (search, filters.city.strip(), filters.stage, filters.page * 10)


@router.post("/search")
async def search(filters: Filter, request: Request):
    rows = await query(*listing(filters))
    counts = rows[0]["counts"]
    items = [row for row in rows[:10] if row["receipt"]]
    for row in items:
        del row["counts"]
        since = getattr(request.app.state, "crm_since", None)
        if since:
            row["archived"] = row["created"] < since or not row["demo"]
    return {"items": items, "more": len(rows) > 10, "counts": counts}


@router.post("/move")
async def move(change: Change, request: Request):
    since = getattr(request.app.state, "crm_since", None)
    if since and not await query("""select 1 from crm.task t join crm.enquiry e using(receipt)
                                    where t.id=%s and e.created>=%s and e.demo""", (change.task, since)):
        raise Problem(403, "history", "Archived tasks are read-only.")
    rows = await query("select crm.move(%s,%s,%s) as changed",
                       (change.task, change.expected, change.target))
    if not rows[0]["changed"]:
        raise Problem(409, "stage", "Check the latest task status before continuing.")
    return {"changed": True}
