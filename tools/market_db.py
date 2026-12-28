"""Install one nonrenewable local discovery gate. No credential or earlier allocation changes."""
from uuid import UUID, uuid4

from app.research import store
from .research_db import sql


def install(parent,run):
    name=store.DB
    if name not in ("bb_s3","bb_s3_stage"):
        raise ValueError("Dedicated research DB required")
    ws=UUID(store.PRIVATE.joinpath("operator").read_text().strip())
    parent,run=UUID(str(parent)),UUID(str(run))
    sql(name,f"""
    begin;
    set search_path=research,pg_catalog;
    create table market(
      singleton boolean primary key default true check(singleton),
      run uuid not null unique references runs(id),
      batch int not null default 0 check(batch between 0 and 30),
      reserved int not null default 0 check(reserved between 0 and 30),
      closed boolean not null default false,
      requests jsonb not null default '[]' check(jsonb_array_length(requests)=reserved)
    );
    insert into runs(id,workspace,request,campaign,revision,config,state)
      select '{run}',workspace,'{uuid4()}',campaign,revision,
         config || '{{"target":50,"locale":"de+en","preview":true}}'::jsonb,'review'
      from runs where id='{parent}' and workspace='{ws}' and config->>'commercial'='true'
      and not exists(select 1 from jobs where state in ('queued','running'));
    insert into market(run) values ('{run}');
    grant select,update(reserved,closed,batch,requests) on market to {name}_worker;
    create view market_totals as select run,reserved,30 as ceiling,closed,
        (select coalesce(sum(measured),0) from research.usage where run=m.run) measured
        from research.market m where exists(select 1 from research.runs r where r.id=m.run
            and r.workspace=nullif(current_setting('app.workspace',true),'')::uuid);
    grant select on market_totals to {name}_reader;
    commit;
    """)


if __name__=="__main__":
    from app.research.market import ledger
    if store.DB!="bb_s3":
        raise SystemExit("Local live DB required.")
    with store.tx(worker=True) as db:
        ledger(db,None,0)
        parent=db.execute("select run from validation where closed").fetchone()["run"]
    run=uuid4()
    install(parent,run)
    print(run)
