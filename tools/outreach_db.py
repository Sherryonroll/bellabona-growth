"""Provision new loopback-only outreach storage, never alter research or CRM tables."""
import argparse
import secrets

from tools.research_db import ROOT, sql


def setup(stage=False):
    name = "bb_s5_stage" if stage else "bb_s5"
    role = name + "_editor"
    path = ROOT/"private"/name/"editor"
    if not sql("postgres", f"select 1 from pg_database where datname='{name}'"):
        if path.exists():
            raise SystemExit("Restore the paired volume first.")
        sql("postgres", f"create database {name}")
    if sql(name, "select to_regclass('studio.events') is null") == "t":
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            with path.open("x") as stream:
                stream.write(secrets.token_hex(32))
        key = path.read_text()
        if len(key) != 64 or not key.isalnum():
            raise SystemExit("Invalid role settings")
        sql(name, f"""begin;
            revoke all on database {name} from public;
            create role {role} login password '{key}' connection limit 6;
            grant connect on database {name} to {role};
            create schema studio;
            create table studio.events(
                workspace uuid not null, campaign uuid not null, company text not null,
                version int not null check(version>0), request uuid not null, fingerprint text not null,
                payload jsonb not null, created timestamptz not null default now(),
                primary key(workspace,campaign,company,version),
                unique(workspace,campaign,request));
            alter table studio.events enable row level security;
            create policy scope on studio.events to {role} using (
                workspace=nullif(current_setting('app.workspace',true),'')::uuid and
                campaign=nullif(current_setting('app.run',true),'')::uuid);
            grant usage on schema studio to {role};
            grant select,insert on studio.events to {role};
            commit;""")
    if not path.exists():
        raise SystemExit("Restore the paired editor credential.")
    print(name, "studio ready")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", action="store_true")
    setup(**vars(parser.parse_args()))
