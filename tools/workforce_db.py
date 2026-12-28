"""One local allocation. Nonrenewable and tied to the previous closed workspace."""
from uuid import UUID, uuid4

from app.research import focus, store
from .research_db import sql


def install(run,register):
    name=store.DB
    if name not in ("bb_s3","bb_s3_stage") or len(register)!=150 or len({r["id"] for r in register})!=150:
        raise ValueError("Check local database and distinct register keys")
    ws=UUID((store.PRIVATE/"operator").read_text().strip())
    run=UUID(str(run))
    with store.tx(str(ws),worker=True) as db:
        f,r=focus.ledger(db)
        if not f["closed"] or r["tickets"]!=231 or r["measured"]!=202:
            raise ValueError("Check frozen baseline")
        parent=UUID(str(f["run"]))
        cfg=db.execute("select config from runs where id=%s and workspace=%s",(parent,ws)).fetchone()["config"]
        if cfg["city"]!="Nuremberg" or cfg["persona"]!="Office Manager" or cfg.get("scope","core")!="core":
            raise ValueError("Campaign mismatch")
    sql(name,f"""
    begin;
    set search_path=research,pg_catalog;
    create table workforce_gate(
      singleton boolean primary key default true check(singleton),
      run uuid not null unique references runs(id),
      requests jsonb not null default '[]' check(jsonb_array_length(requests)<=30),
      decisions jsonb not null default '[]', assessment jsonb not null default '[]',
      ceiling int not null default 2 check(ceiling in (2,5,6,15,30)),
      closed boolean not null default false
    );
    insert into runs(id,workspace,request,campaign,revision,config,state)
      select '{run}',workspace,'{uuid4()}',campaign,revision,
          config || '{{"target":50,"preview":false}}'::jsonb,'review'
      from runs where id='{parent}' and workspace='{ws}'
        and not exists(select 1 from jobs where state in ('queued','running'));
    insert into workforce_gate(run) values ('{run}');
    grant select,update(requests,decisions,assessment,ceiling,closed) on workforce_gate to {name}_worker;
    create view workforce_totals as select run,jsonb_array_length(requests) as reserved,ceiling,closed,
        assessment,(select coalesce(sum(measured),0) from research.usage where run=f.run) measured
        from research.workforce_gate f where exists(select 1 from research.runs r where r.id=f.run
            and r.workspace=nullif(current_setting('app.workspace',true),'')::uuid);
    grant select on workforce_totals to {name}_reader;
    commit;
    """)
    with store.tx(str(ws),worker=True) as db:
        db.execute("update workforce_gate set assessment=%s where run=%s and assessment='[]'::jsonb",
                   (store.Jsonb(register),run))
