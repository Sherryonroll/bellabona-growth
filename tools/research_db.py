"""Provision only dedicated local research DBs in the existing loopback Compose service."""
import argparse
import secrets
import subprocess
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def sql(database, command):
    p = subprocess.run(["docker", "--context", "desktop-linux", "exec", "-i", "bb-s2-safe-db-1",
                        "psql", "-XAtq", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", database],
                       input=command, text=True, capture_output=True, timeout=30)
    if p.returncode:
        # Never echo credential-bearing SQL.
        raise SystemExit("Local research setup failed: " + next(
            (line[:100] for line in p.stderr.splitlines() if "ERROR:" in line and "password" not in line), "check Docker"))
    return p.stdout.strip()


def setup(stage=False, ceiling=None):
    name = "bb_s3_stage" if stage else "bb_s3"
    folder = ROOT / "private" / name
    folder.mkdir(exist_ok=True, parents=True)
    if not sql("postgres", f"select 1 from pg_database where datname='{name}'"):
        if (folder / "worker").exists():
            raise SystemExit("Existing workspace without database. Restore its volume before continuing.")
        sql("postgres", f"create database {name};")
    if sql(name, "select to_regclass('research.budget') is null") == "t":
        header = ""
        for role in ["reader", "worker"]:
            path = folder / role
            if not path.exists():
                with path.open("x") as f:
                    f.write(secrets.token_hex(32))
            password = path.read_text()
            if len(password) != 64 or not password.isalnum():
                raise SystemExit("Invalid private role settings")
            user = name + "_" + role
            header += f"\\set {role} {user}\ncreate role {user} login password '{password}' connection limit 8;\n"
        migration = (ROOT / "tools/research.sql").read_text(encoding="utf-8")
        sql(name, migration.replace("begin;", "begin;\n" + header +
            f"revoke connect on database {name} from public; grant connect on database {name} to :reader,:worker;"))
    if sql(name, "select count(*) from information_schema.columns where table_schema='research' and table_name='snapshots' and column_name='edition'")=="0":
        sql(name, """begin;
          alter table research.snapshots add column edition int not null default 1;
          alter table research.snapshots drop constraint snapshots_run_identity_key,
             add unique(run,identity,edition);
          commit;""")
    sql(name,"alter table research.runs add column if not exists screening jsonb not null default '[]'::jsonb")
    if not (folder / "operator").exists():
        (folder / "operator").write_text(str(uuid4()))
    if ceiling is not None:
        sql(name, f"update research.budget set ceiling={int(ceiling)};")
    print(name, "reserved | ceiling", sql(name, "select reserved,ceiling from research.budget"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", action="store_true")
    parser.add_argument("--ceiling", type=int, choices=[30, 105, 135, 150])
    setup(**vars(parser.parse_args()))
