"""Append-only version history. RLS and a transaction lock protect replay and concurrent edits."""
import os
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ..core import Problem
from ..demo_paths import resource


def database():
    if os.environ.get("BB_RECOVERY_STAGE")=="1":
        return "bb_s82_stage"
    return "bb_s5_stage" if os.environ.get("BB_STUDIO_STAGE") == "1" else "bb_s5"


@contextmanager
def tx(portfolio):
    name = database()
    # The unified launcher pairs saved, held drafts with a separate synthetic editor.
    if (name == "bb_s82_stage" and portfolio.get("synthetic") is True
            and portfolio.get("local_practice") is True and os.environ.get("BB_STUDIO_STAGE") == "1"):
        name = "bb_s5_stage"
    if name.endswith("_stage") != (portfolio.get("synthetic") is True or (name=="bb_s82_stage" and portfolio.get("engine_stage") is True)):
        raise Problem(403, "scope", "Check assessment and staging isolation.")
    ws, run = UUID(portfolio["workspace"]), UUID(portfolio["run"])
    try:
        with psycopg.connect(host="127.0.0.1", port=54329 if name=="bb_s82_stage" else 54322, dbname=name, user=name+"_editor",
                             password=(resource(name)/"editor").read_text(),
                             options="-c search_path=pg_catalog,studio -c statement_timeout=4000",
                             connect_timeout=3, row_factory=dict_row) as db:
            db.execute("select set_config('app.workspace',%s,true), set_config('app.run',%s,true)",
                       (str(ws), str(run)))
            yield db
    except (OSError, psycopg.Error):
        raise Problem(503, "database", "Studio unavailable. Check storage and reload before retrying.") from None


def records(db, company=None, persona=None):
    if company:
        rows = db.execute("""select * from events where company=%s
                             order by version desc limit 30""", (company,)).fetchall()
    elif persona:
        # A buyer switch hides the previous branch. Keep a monotonic company-wide
        # concurrency token so an old tab cannot overwrite another persona's save.
        rows = db.execute("""select distinct on(company) *,
                            max(version) over(partition by company) head
                            from events order by company,(payload->>'persona'=%s) desc,version desc""",
                          (persona,)).fetchall()
    else:
        rows = db.execute("""select distinct on(company) * from events
                            order by company,version desc""").fetchall()
    return [dict(r["payload"], version=r.get("head", r["version"]), saved_version=r["version"],
                 created=r["created"].isoformat()) for r in rows]


def check(db, cmd, fingerprint, company):
    old = db.execute("select fingerprint, version from events where request=%s", (cmd.key,)).fetchone()
    if old:
        if old["fingerprint"] != fingerprint:
            raise Problem(409, "conflict", "This request key belongs to a different edit.")
        return old["version"]
    if cmd.version != (company["version"] if company else 0):
        raise Problem(409, "conflict", "Another edit was saved. Reload and compare versions.")
    return None


def append(db, cmd, fingerprint, payload):
    db.execute("""insert into events(workspace,campaign,company,version,request,fingerprint,payload)
        values(current_setting('app.workspace')::uuid,current_setting('app.run')::uuid,%s,%s,%s,%s,%s)""",
               (cmd.company, cmd.version+1, cmd.key, fingerprint, Jsonb(payload)))
