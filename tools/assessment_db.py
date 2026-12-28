"""Install the private, append-only review log in the isolated local research DB."""
from app.research import store
from .research_db import sql


def install():
    name=store.DB
    if name not in ("bb_s3","bb_s3_stage"):
        raise ValueError("Isolated research database only")
    sql(name,f"""
    begin;
    set search_path=research,pg_catalog;
    create table if not exists assessment_inputs(
        workspace uuid not null,run uuid primary key references runs(id), inputs jsonb not null);
    create table if not exists assessment_editions(
        workspace uuid not null,run uuid references assessment_inputs(run),
        edition int not null,request uuid not null,action jsonb not null,
        result jsonb not null,created timestamptz not null default now(),
        primary key(run,edition),unique(workspace,request));
    alter table assessment_inputs enable row level security;
    alter table assessment_editions enable row level security;
    drop policy if exists scoped on assessment_inputs;
    drop policy if exists scoped on assessment_editions;
    create policy scoped on assessment_inputs using
      (workspace=nullif(current_setting('app.workspace',true),'')::uuid and exists
        (select 1 from runs r where r.id=run and r.workspace=assessment_inputs.workspace));
    create policy scoped on assessment_editions using
      (workspace=nullif(current_setting('app.workspace',true),'')::uuid and exists
        (select 1 from runs r where r.id=run and r.workspace=assessment_editions.workspace));
    grant select on assessment_inputs,assessment_editions to {name}_reader,{name}_worker;
    grant insert on assessment_inputs,assessment_editions to {name}_worker;
    grant insert on assessment_editions to {name}_reader;
    commit;
    """)


if __name__=="__main__":
    install()
