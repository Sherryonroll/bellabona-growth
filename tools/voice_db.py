"""Create only isolated loopback S6 storage, never touch research or CRM data."""
import argparse
import re
import secrets

from app.voice.vault import dpapi
from tools.research_db import ROOT, sql


def setup(stage=False):
    name = "bb_s6_stage" if stage else "bb_s6"
    role = name + "_operator"
    path = ROOT / "private" / name / "operator.dpapi"
    if not sql("postgres", f"select 1 from pg_database where datname='{name}'"):
        if path.exists():
            raise SystemExit("Restore the paired volume first.")
        sql("postgres", f"create database {name}")
    if sql(name, "select to_regclass('voice.budget') is null") == "t":
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            with path.open("xb") as f:
                f.write(dpapi(secrets.token_hex(32).encode(), encrypt=True))
        key = dpapi(path.read_bytes()).decode("ascii")
        if not re.fullmatch("[0-9a-f]{64}", key):
            raise SystemExit("Invalid protected role.")
        sql(name, f"""begin;
            revoke all on database {name} from public;
            create role {role} login password '{key}' connection limit 6;
            grant connect on database {name} to {role};
            create schema voice;
            create table voice.budget(
                workspace uuid primary key, spent integer not null default 0 check(spent>=0),
                pending uuid, reserved integer not null default 0 check(reserved between 0 and 600),
                check ((pending is null)=(reserved=0)));
            create table voice.sessions(
                workspace uuid not null, campaign uuid not null, request uuid not null,
                context jsonb not null, created timestamptz not null default now(),
                call_id text unique, cents integer check(cents>=0), primary key(workspace,request));
            alter table voice.budget enable row level security;
            alter table voice.sessions enable row level security;
            create policy limits on voice.budget to {role}
              using (workspace=current_setting('app.workspace',true)::uuid);
            create policy scope on voice.sessions to {role}
              using (workspace=current_setting('app.workspace',true)::uuid and
                     campaign=current_setting('app.run',true)::uuid);
            grant usage on schema voice to {role};
            grant select,insert on voice.sessions,voice.budget to {role};
            grant update(call_id,cents) on voice.sessions to {role};
            grant update(spent,pending,reserved) on voice.budget to {role};
            commit;""")
    if not path.exists():
        raise SystemExit("Restore the paired private role.")
    if sql(name, "select count(*) from information_schema.columns where table_schema='voice' and table_name='budget' and column_name='used_ms'") == "0":
        # Old receipts did not record time. Charge the full prior ceiling per
        # settlement and preserve every pending hold. Never reset spend.
        sql(name, f"""begin;
            lock table voice.budget, voice.sessions in access exclusive mode;
            alter table voice.budget
                add used_ms bigint not null default 0 check(used_ms>=0),
                add reserved_ms integer not null default 0 check(reserved_ms between 0 and 240000);
            alter table voice.sessions add duration_ms integer check(duration_ms>=0);
            update voice.sessions set duration_ms=240000 where cents is not null;
            update voice.budget b set
                used_ms=(select count(*)*240000 from voice.sessions s
                         where s.workspace=b.workspace and s.cents is not null),
                reserved_ms=case when pending is null then 0 else 240000 end;
            alter table voice.budget add check ((pending is null)=(reserved_ms=0));
            alter table voice.sessions add check ((cents is null)=(duration_ms is null));
            grant update(used_ms,reserved_ms) on voice.budget to {role};
            grant update(duration_ms) on voice.sessions to {role};
            commit;""")
    print(name, "ready")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", action="store_true")
    setup(parser.parse_args().stage)
