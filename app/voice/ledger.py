"""A workspace-wide credit hold and campaign-scoped idempotency receipts."""
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from ..demo_paths import resource
from .vault import dpapi, VoiceError

CEILING = 600
LIMIT_MS = 26 * 60_000
MAX_MS = 240_000
# V2 planning allowance: 8,000 context tokens (double the entire
# 11-cent/min rate) plus 12 cents for analysis and rounding per call.
# Account pricing, credit-only billing and disabled extras are manual gates.
RESERVE_CENTS = 4 * (11 * 2) + 12


class Ledger:
    def __init__(self, workspace, campaign, stage=False):
        self.ws, self.run = UUID(workspace), UUID(campaign)
        self.name = "bb_s6_stage" if stage else "bb_s6"

    @contextmanager
    def transaction(self):
        try:
            path = resource(self.name) / "operator.dpapi"
            with psycopg.connect(host="127.0.0.1", hostaddr="127.0.0.1", port=54322,
                    dbname=self.name, user=self.name+"_operator", password=dpapi(path.read_bytes()).decode("ascii"),
                    connect_timeout=3, row_factory=dict_row,
                    options="-c search_path=pg_catalog,voice -c statement_timeout=4000") as db:
                db.execute("select set_config('app.workspace',%s,true), set_config('app.run',%s,true)",
                           (str(self.ws),str(self.run)))
                yield db
        except (psycopg.Error, OSError, ValueError):
            raise VoiceError("ledger_unavailable") from None

    def balance(self):
        with self.transaction() as db:
            row = db.execute("select spent,pending,used_ms from budget").fetchone()
            if not row:
                return CEILING, LIMIT_MS
            if row["pending"]:
                return 0, 0
            return max(0, CEILING-row["spent"]), max(0,LIMIT_MS-row["used_ms"])

    def remaining(self):
        return self.balance()[0]

    def pending(self):
        with self.transaction() as db:
            row = db.execute("select pending from budget").fetchone()
            return row["pending"].hex if row and row["pending"] else None

    def reserve(self, key, confirmed, context, duration_ms):
        with self.transaction() as db:
            db.execute("insert into budget(workspace) values(%s) on conflict do nothing", (self.ws,))
            row = db.execute("select spent,pending,used_ms from budget for update").fetchone()
            if (type(duration_ms) is not int or not 0 < duration_ms <= MAX_MS
                    or row["used_ms"] + duration_ms > LIMIT_MS or row["pending"]
                    or type(confirmed) is not int or min(confirmed, CEILING-row["spent"]) < RESERVE_CENTS):
                raise VoiceError("budget_held")
            db.execute("insert into sessions(workspace,campaign,request,context) values(%s,%s,%s,%s)",
                       (self.ws, self.run, UUID(key), Jsonb({**context,"reserved_ms":duration_ms,"reserved_cents":RESERVE_CENTS})))
            db.execute("update budget set pending=%s,reserved=%s,reserved_ms=%s", (UUID(key), RESERVE_CENTS, duration_ms))

    def attempts(self, key=None):
        # Both dimensions are also enforced by PostgreSQL row-level security.
        with self.transaction() as db:
            return db.execute("""select request,call_id,created,context,cents,duration_ms
                from sessions where workspace=%s and campaign=%s
                and (%s::uuid is null or request=%s::uuid) order by created desc""",
                (self.ws,self.run,key,key)).fetchall()

    def get(self, key):
        with self.transaction() as db:
            row = db.execute("select call_id,context,cents,duration_ms from sessions where request=%s", (UUID(key),)).fetchone()
            if not row:
                raise VoiceError("unknown_session")
            return row

    def attach(self, key, call_id):
        with self.transaction() as db:
            if db.execute("""update sessions set call_id=%s where request=%s and call_id is null
                          and cents is null""", (call_id, UUID(key))).rowcount != 1:
                raise VoiceError("session_conflict")

    def settle(self, key, call_id, cents, duration_ms):
        with self.transaction() as db:
            wallet = db.execute("select pending from budget for update").fetchone()
            row = db.execute("select cents,duration_ms from sessions where request=%s and call_id=%s for update",
                             (UUID(key),call_id)).fetchone()
            if (not row or type(cents) is not int or cents < 0
                    or type(duration_ms) is not int or duration_ms < 0):
                raise VoiceError("settlement_conflict")
            if row["cents"] == cents and row["duration_ms"] == duration_ms:
                return
            if row["cents"] is not None or not wallet or wallet["pending"] != UUID(key):
                raise VoiceError("settlement_conflict")
            db.execute("update sessions set cents=%s,duration_ms=%s where request=%s", (cents,duration_ms,UUID(key)))
            # Count provider overruns in full even if they exceed a reservation.
            db.execute("""update budget set spent=spent+%s,used_ms=used_ms+%s,
                       pending=null,reserved=0,reserved_ms=0""", (cents,duration_ms))
