"""One private campaign workspace per explicitly paired Windows launcher."""
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ..core import Problem
from ..voice.vault import dpapi, VoiceError
from .catalog import read_csv, prepare


def require(ok, message="Open the private Creative Studio launcher."):
    if not ok:
        raise Problem(409, "scope", message)


class Store:
    def __init__(self, stage=False):
        self.name = "bb_s8_stage" if stage else "bb_s8"
        from ..demo_paths import resource
        self.root = resource(self.name)
        self.workspace = UUID((self.root / "workspace").read_text().strip())
        self.briefs = read_csv(self.root / "briefs.csv")

    @contextmanager
    def connect(self):
        try:
            with psycopg.connect(host="127.0.0.1", hostaddr="127.0.0.1", port=54322,
                     dbname=self.name, user=self.name+"_operator", connect_timeout=3,
                     password=dpapi((self.root / "operator.dpapi").read_bytes()).decode("ascii"),
                     row_factory=dict_row, options="-c search_path=pg_catalog,creative -c statement_timeout=5000 -c lock_timeout=2500") as db:
                db.execute("select set_config('creative.workspace',%s,true)", (str(self.workspace),))
                yield db
        except (psycopg.Error, OSError, VoiceError):
            raise Problem(503, "storage", "Check local S8 storage and reload this run.") from None

    def submit(self, batch):
        items = prepare(self.briefs, batch)
        with self.connect() as db:
            db.execute("select pg_advisory_xact_lock(8031)")
            old = db.execute("select item from jobs where batch=%s order by slot", (batch.key,)).fetchall()
            if old:
                require([j["item"] for j in old] == items, "Run key already used for a different brief.")
                return
            queued = db.execute("select count(*) n from jobs where state in ('queued','running')").fetchone()["n"]
            require(queued+len(items)<=max(6,len(items)), "Queue busy. Wait for the current jobs to finish.")
            active=db.execute("""select batch,array_agg(item->>'revision' order by slot) versions
                  from jobs group by batch having bool_or(state in ('running','queued'))""").fetchall()
            require(all(set(r["versions"]).isdisjoint(i["revision"] for i in items) for r in active),
                    "Already rendering. Open the active run in history.")
            for i, item in enumerate(items):
                db.execute("insert into jobs(workspace,batch,slot,item) values(%s,%s,%s,%s)",
                           (self.workspace,batch.key,i,Jsonb(item)))

    def recent(self):
        with self.connect() as db:
            return db.execute("""select batch,min(created) created, count(*) units,
                bool_or((item->>'variant')::boolean) variant,min(item->>'city') city, min(item->>'language') language,
                count(*) filter(where state='passed') passed from jobs
                group by batch order by created desc limit 50""").fetchall()

    def jobs(self, batch):
        with self.connect() as db:
            rows = db.execute("""select batch,slot,item,created,state,attempt,progress,info,error,decision
                                  from jobs where batch=%s order by slot""", (batch,)).fetchall()
            if not rows:
                raise Problem(404, "run", "No such run in this workspace.")
            return rows

    def directory(self, row):
        path = self.root / str(self.workspace) / str(UUID(str(row["batch"]))) / str(int(row["slot"])) / str(int(row["attempt"]))
        require(path.resolve() == path.absolute(), "Invalid private directory.")
        return path

    def retry(self, batch, slot):
        with self.connect() as db:
            changed = db.execute("""update jobs set state='queued',progress=0,error=null
                 where batch=%s and slot=%s and state='failed' and attempt<3""", (batch,slot))
            require(changed.rowcount == 1, "Only failed items with retries left can restart.")
