"""Install the single-use research allocation. No changes to S3 counters or roles."""
from .research_db import sql
from app.research.store import DB

if __name__ == "__main__":
    assert DB in {"bb_s3", "bb_s3_stage"}
    print(sql(DB, f"""
    begin;
    set search_path=research,pg_catalog;
    create table if not exists pilot (
        singleton boolean primary key default true check(singleton),
        run uuid unique references runs(id),
        ceiling integer not null default 0 check(ceiling between 0 and 50),
        reserved integer not null default 0 check(reserved between 0 and ceiling),
        closed boolean not null default false
    );
    insert into pilot default values on conflict do nothing;
    grant select,update(reserved,closed) on pilot to {DB}_worker;
    create or replace view pilot_totals as
        select p.reserved,p.ceiling,p.closed,
        (select coalesce(sum(measured),0) from research.usage where run=p.run) measured
        from research.pilot p;
    grant select on pilot_totals to {DB}_reader;
    commit;
    select current_database(),reserved,ceiling from pilot;
    """))
