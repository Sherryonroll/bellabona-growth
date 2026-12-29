"""Provision new loopback-only pilot storage. No application database upgrades."""
import argparse
import secrets
from uuid import uuid4

from app.voice.vault import dpapi
from tools.research_db import ROOT, sql


def setup(stage):
    name = "bb_s8_stage" if stage else "bb_s8"
    role = name + "_operator"
    folder = ROOT / "private" / name
    folder.mkdir(exist_ok=True, parents=True)
    key = folder / "operator.dpapi"
    workspace = folder / "workspace"
    if not sql("postgres", f"select 1 from pg_database where datname='{name}'"):
        if key.exists():
            raise SystemExit("Restore paired S8 storage first.")
        sql("postgres", f"create database {name}")
    if sql(name, "select to_regclass('creative.jobs') is null") == "t":
        if not key.exists():
            key.write_bytes(dpapi(secrets.token_hex(32).encode(), encrypt=True))
        secret = dpapi(key.read_bytes()).decode("ascii")
        if len(secret) != 64 or not secret.isalnum():
            raise SystemExit("Invalid S8 role key.")
        sql(name, f"""begin;
            revoke all on database {name} from public;
            create role {role} login password '{secret}' connection limit 10;
            grant connect on database {name} to {role};
            create schema creative;
            grant usage on schema creative to {role};
            create table creative.jobs(
              workspace uuid not null, batch uuid not null, slot smallint not null,
              created timestamptz not null default now(), item jsonb not null,
              state text not null default 'queued', attempt int not null default 0,
              progress int not null default 0, info jsonb, error text,
              decision text not null default 'pending', primary key(workspace,batch,slot));
            alter table creative.jobs enable row level security;
            create policy scoped on creative.jobs using
              (workspace=current_setting('creative.workspace',true)::uuid);
            grant select,insert,update on creative.jobs to {role};
            commit;""")
        workspace.write_text(str(uuid4()), encoding="ascii")
    if not key.exists() or not workspace.exists():
        raise SystemExit("Restore original S8 credentials and workspace.")
    print(name, "ready")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", action="store_true")
    setup(parser.parse_args().stage)
