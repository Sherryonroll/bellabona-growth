"""Offline test harness. Separate loopback PostgreSQL instance, no existing volume or provider key."""
import os
import secrets
import subprocess
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
NAME = "bb_s82_stage"
BASE = ROOT / "private" / NAME
CONTAINER = "bb-s82-isolated"
PORT = 54329


def docker(*args, data=None, check=True):
    proc = subprocess.run(["docker", "--context", "desktop-linux", *args], input=data, text=True,
                          capture_output=True, timeout=40, encoding="utf-8")
    if check and proc.returncode:
        # Never include SQL, credentials, or server configuration in errors.
        raise SystemExit("Local staging failed. " + next((s[:140] for s in proc.stderr.splitlines()
                         if "ERROR:" in s and "password" not in s), "Check the dedicated container."))
    return proc


def sql(command):
    return docker("exec", "-i", CONTAINER, "psql", "-XAtq", "-v", "ON_ERROR_STOP=1",
                  "-U", "postgres", "-d", NAME, data=command).stdout.strip()


def setup():
    BASE.mkdir(parents=True, exist_ok=True)
    env = BASE/"postgres.env"
    if not env.exists():
        with env.open("x") as f:
            f.write("POSTGRES_PASSWORD="+secrets.token_hex(32)+"\nPOSTGRES_DB="+NAME+"\n")
        for role in ["reader", "worker", "editor", "operator"]:
            with (BASE/role).open("x") as f:
                f.write(str(uuid4()) if role=="operator" else secrets.token_hex(32))
    marker=(BASE/"operator").read_text()
    if docker("inspect",CONTAINER,check=False).returncode:
        docker("run","--pull=never","-d","--name",CONTAINER,"--label","s82="+marker,
               "--env-file",str(env),"-p",f"127.0.0.1:{PORT}:5432","postgres:17.12-alpine")
    if docker("inspect","--format",'{{index .Config.Labels "s82"}}',CONTAINER).stdout.strip()!=marker:
        raise SystemExit("Staging identity mismatch.")
    if docker("inspect","--format","{{.State.Running}}",CONTAINER).stdout.strip()!="true":
        docker("start",CONTAINER)
    for _ in range(50):
        if not docker("exec",CONTAINER,"pg_isready","-h","127.0.0.1","-U","postgres",check=False).returncode:
            break
        time.sleep(.5)
    prefix=""
    for role in ["reader","worker","editor"]:
        password=(BASE/role).read_text()
        assert len(password)==64 and password.isalnum()
        prefix+=f"\\set {role} {NAME}_{role}\n"
        if not sql(f"select 1 from pg_roles where rolname='{NAME}_{role}'"):
            sql(f"create role {NAME}_{role} login password '{password}' connection limit 8")
    if not sql("select to_regclass('research.runs')"):
        sql(prefix+(ROOT/"tools/research.sql").read_text(encoding="utf-8")+"""
          alter table research.snapshots add column edition int not null default 1;
          alter table research.snapshots drop constraint snapshots_run_identity_key,
             add unique(run,identity,edition);
          alter table research.runs add column screening jsonb not null default '[]';
        """)
    if not sql("select to_regclass('research.engine_grants')"):
        sql(prefix+(ROOT/"tools/lead_engine.sql").read_text(encoding="utf-8"))
    if not sql("select to_regclass('studio.events')"):
        sql(prefix+"""
          begin;
          create schema studio;
          create table studio.events(
              workspace uuid not null, campaign uuid not null, company text not null,
              version int not null check(version>0), request uuid not null, fingerprint text not null,
              payload jsonb not null, created timestamptz not null default now(),
              primary key(workspace,campaign,company,version), unique(workspace,campaign,request));
          alter table studio.events enable row level security;
          create policy scope on studio.events to :editor using (
              workspace=nullif(current_setting('app.workspace',true),'')::uuid and
              campaign=nullif(current_setting('app.run',true),'')::uuid);
          grant usage on schema studio to :editor;
          grant select,insert on studio.events to :editor;
          commit;
        """)
    print("S8.2 isolated storage ready on loopback", PORT)


if __name__=="__main__":
    setup()
