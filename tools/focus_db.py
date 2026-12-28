"""One local, nonrenewable enrichment allocation bound to six reviewed inventory rows."""
from uuid import UUID, uuid4

from app.research import store
from .research_db import sql


def install(parent,run,keys):
    name=store.DB
    if name not in ("bb_s3","bb_s3_stage") or len(keys)!=6 or len(set(keys))!=6:
        raise ValueError("Check local database and six distinct keys")
    ws=UUID(store.PRIVATE.joinpath("operator").read_text().strip())
    parent,run=UUID(str(parent)),UUID(str(run))
    with store.tx(str(ws),worker=True) as db:
        row=db.execute("""select screening from runs where id=%s and workspace=%s
            and config->>'commercial'='true' and config->>'preview'='true'""",(parent,ws)).fetchone()
        eligible={r["canonical"]:r for r in row["screening"] if r["category"] in ("A","B")}
        if any(k not in eligible or not eligible[k]["excerpt"] for k in keys):
            raise ValueError("Inventory mismatch")
        if name=="bb_s3":
            from app.research.market import ledger
            if not db.execute("select 1 from market where closed and run=%s and reserved=20",(parent,)).fetchone():
                raise ValueError("Check discovery gate")
            if ledger(db,parent,20)["measured"]!=188:
                raise ValueError("Check ledger")
    # Only UUIDs and the restricted DB name are interpolated. No employer data in DDL.
    sql(name,f"""
    begin;
    set search_path=research,pg_catalog;
    create table focus(
      singleton boolean primary key default true check(singleton),
      run uuid not null unique references runs(id),parent uuid not null references runs(id),
      targets jsonb not null default '[]',stage int not null default 1 check(stage in (1,2)),
      closed boolean not null default false,decision jsonb,
      requests jsonb not null default '[]' check(jsonb_array_length(requests)<=18),
      direct jsonb not null default '[]' check(jsonb_array_length(direct)<=36)
    );
    insert into runs(id,workspace,request,campaign,revision,config,state)
      select '{run}',workspace,'{uuid4()}',campaign,revision,
          config || '{{"target":6,"preview":false}}'::jsonb,'review'
      from runs where id='{parent}' and workspace='{ws}'
        and not exists(select 1 from jobs where state in ('queued','running'));
    insert into focus(run,parent) values ('{run}','{parent}');
    grant select,update(targets,closed,stage,requests,direct,decision) on focus to {name}_worker;
    create view focus_totals as select run,jsonb_array_length(requests) as reserved,18 as ceiling,closed,
        (select coalesce(sum(measured),0) from research.usage where run=f.run) measured
        from research.focus f where exists(select 1 from research.runs r where r.id=f.run
            and r.workspace=nullif(current_setting('app.workspace',true),'')::uuid);
    grant select on focus_totals to {name}_reader;
    commit;
    """)
    with store.tx(str(ws),worker=True) as db:
        db.execute("update focus set targets=%s where run=%s and targets='[]'::jsonb",
                   (store.Jsonb([eligible[k] for k in keys]),run))
