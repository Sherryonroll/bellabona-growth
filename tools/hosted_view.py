"""On-demand, read-only view of the existing assessment operator's enquiries."""
import asyncio
from hashlib import sha256
import psycopg
from psycopg.rows import dict_row

from app.core import ROOT, Problem
from app.crm import Filter, listing
from app.voice.vault import dpapi

HOST = "aws-1-eu-west-1.pooler.supabase.com"
CA = "700723581420dd1ac98fd7e9ac529f0ef210eadcaf87fc868a3ad7d114c2f3b7"


def read(filters):
    base = ROOT.parents[2] / "hosted-s2"
    host, ca, key = [base / f for f in ("verified-host.txt", "prod-ca-2021.crt", "operator.dpapi")]
    if any(p.resolve()!=p for p in (host,ca,key)) or host.read_text().strip()!=HOST or sha256(ca.read_bytes()).hexdigest()!=CA:
        raise ValueError("Unverified operator configuration")
    secret = dpapi(key.read_bytes())
    if len(secret)!=32:
        raise ValueError("Invalid operator configuration")
    with psycopg.connect(host=HOST, port=5432, dbname="postgres", user="bb_operator.exampleprojectrefabc",
                         password=secret.hex(),sslrootcert=str(ca),sslmode="verify-full",gssencmode="disable",
                         connect_timeout=4,prepare_threshold=None,row_factory=dict_row) as db:
        db.read_only=True
        db.execute("SET LOCAL statement_timeout = '4s'")
        if db.execute("SELECT current_user AS actor, current_setting('transaction_read_only') AS ro").fetchone()!=dict(actor="bb_operator",ro="on"):
            raise ValueError("Operator scope unavailable")
        sql, params = listing(filters)
        rows=db.execute(sql,params).fetchall()
        db.rollback()
    return dict(items=[dict(r,archived=True) for r in rows[:10] if r["receipt"]],
                counts=rows[0]["counts"], more=len(rows)>10)


def attach(app):
    slot=asyncio.Lock()

    @app.post("/api/v1/crm/hosted")
    async def hosted(filters:Filter):
        if slot.locked():
            raise Problem(429,"busy","A hosted refresh is already running.")
        async with slot:
            try:
                return await asyncio.to_thread(read,filters)
            except Exception:
                raise Problem(503,"hosted","Hosted view unavailable. Check the operator connection and retry.") from None

