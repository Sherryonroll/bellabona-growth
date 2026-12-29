"""Provision only the two local S7 databases. Never read a hosted connection."""
import argparse
import re
import secrets

from app.voice.vault import dpapi
from tools.research_db import ROOT, sql


def setup(stage=False):
    name = "bb_s7_stage" if stage else "bb_s7"
    role = name + "_operator"
    path = ROOT / "private" / name / "operator.dpapi"
    if not sql("postgres", f"select 1 from pg_database where datname='{name}'"):
        if path.exists():
            raise SystemExit("Restore the paired volume first.")
        sql("postgres", f"create database {name}")
    if sql(name, "select to_regclass('booking.cases') is null") == "t":
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            with path.open("xb") as f:
                f.write(dpapi(secrets.token_hex(32).encode(), encrypt=True))
        key = dpapi(path.read_bytes()).decode("ascii")
        if not re.fullmatch("[0-9a-f]{64}", key):
            raise SystemExit("Invalid protected role.")
        schema = (ROOT / "tools/booking.sql").read_text(encoding="utf-8")
        sql(name, f"""begin;
            revoke all on database {name} from public;
            create role {role} login password '{key}' connection limit 6;
            grant connect on database {name} to {role};
            create schema booking;
            grant usage on schema booking to {role};
            set local search_path = booking, pg_catalog;
            """ + schema.replace("s7_role", role) + "commit;")
    if path.exists() and sql(name, "select to_regclass('booking.amendments') is null") == "t":
        migration = (ROOT / "tools/amendments.sql").read_text(encoding="utf-8")
        sql(name, "begin; set local search_path = booking, pg_catalog; " +
            migration.replace("s7_role",role) + "commit;")
    if not path.exists() or sql(name, "select count(*) from pg_tables where schemaname='booking' and rowsecurity") != "7":
        raise SystemExit("Check S7 volume and database pairing.")
    print(name, "ready. Seven protected tables.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", action="store_true")
    setup(parser.parse_args().stage)
