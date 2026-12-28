"""One local, non-renewable workforce conversion review."""
from uuid import UUID, uuid4

from app.research import store, workforce_first
from .research_db import sql


def install(run, targets):
    name = store.DB
    if name not in ("bb_s3", "bb_s3_stage") or len(targets) != 13:
        raise ValueError("Check isolated database and directory reconciliation")
    ws = UUID((store.PRIVATE / "operator").read_text().strip())
    run = UUID(str(run))
    with store.tx(str(ws), worker=True) as db:
        g, r = workforce_first.ledger(db)
        if not g["closed"] or r["tickets"] != 243 or r["measured"] != 213 or r["problems"]:
            raise ValueError("Unverified baseline")
        parent = UUID(str(g["run"]))
        pages = workforce_first.pages(db, g)
        if (len({t["employer"] for t in targets}) != 13 or sum(t["initial"] for t in targets) != 6
                or sum(t["quantity"] >= 50 for t in targets) != 11):
            raise ValueError("Check distinct subjects")
        for t in targets:
            page = pages[t["source"]]
            if (t["employer"] not in page["text"] or str(t["quantity"])+" Beschäftigte (Standort)" not in page["text"]
                    or t["initial"] and t["quantity"] < 50):
                raise ValueError("Unverified source")
    sql(name, f"""
    begin;
    set search_path=research,pg_catalog;
    create table verification(
      singleton boolean primary key default true check(singleton),
      run uuid not null unique references runs(id),
      targets jsonb not null default '[]', assessment jsonb not null default '[]',
      requests jsonb not null default '[]' check(jsonb_array_length(requests)<=45),
      direct jsonb not null default '[]' check(jsonb_array_length(direct)<=66),
      probes jsonb not null default '[]', decision jsonb, reading jsonb,
      cooldown double precision not null default 0,
      closed boolean not null default false
    );
    insert into runs(id,workspace,request,campaign,revision,config,state)
      select '{run}',workspace,'{uuid4()}',campaign,revision,config,'review'
      from runs where id='{parent}' and workspace='{ws}'
        and config->>'city'='Nuremberg' and config->>'persona'='Office Manager'
        and not exists(select 1 from jobs where state in ('queued','running'));
    insert into verification(run) values ('{run}');
    grant select,update(targets,requests,direct,assessment,probes,decision,reading,cooldown,closed)
      on verification to {name}_worker;
    create view verification_totals as select run,jsonb_array_length(requests) as reserved,45 as ceiling,
        closed,assessment,cooldown>extract(epoch from now()) as limited,
        (select coalesce(sum(measured),0) from research.usage where run=f.run) measured
        from research.verification f where exists(select 1 from research.runs r where r.id=f.run
            and r.workspace=nullif(current_setting('app.workspace',true),'')::uuid);
    grant select on verification_totals to {name}_reader;
    commit;
    """)
    with store.tx(str(ws), worker=True) as db:
        db.execute("update verification set targets=%s where run=%s", (store.Jsonb(targets), run))
