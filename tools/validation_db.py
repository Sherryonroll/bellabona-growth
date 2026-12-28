"""One-time allocation in the dedicated local research DB. Never rebind or reopen."""
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

from app.research import store
from .research_db import sql


def install(parent, digest, run):
    name=store.DB
    assert name in ("bb_s3","bb_s3_stage")
    parent,run=UUID(str(parent)),UUID(str(run))
    assert len(digest)==64 and bytes.fromhex(digest).hex()==digest
    ws=UUID(store.PRIVATE.joinpath("operator").read_text().strip())
    # DDL intentionally fails on a second installation.
    sql(name,f"""
    begin;
    set search_path=research,pg_catalog;
    create table validation (
        singleton boolean primary key default true check(singleton),
        run uuid unique not null references runs(id), digest text not null,
        reserved int not null default 0 check(reserved between 0 and 36),
        slot int not null default 0 check(slot between 0 and 4),
        closed boolean not null default false
    );
    insert into runs(id,workspace,request,campaign,revision,config,state)
      select '{run}',workspace,'{uuid4()}',campaign,revision,
       config || '{{"target":4,"locale":"de+en"}}'::jsonb,'review'
      from runs where id='{parent}' and workspace='{ws}' and config->>'commercial'='true'
      and not exists(select 1 from jobs where state in ('queued','running'));
    insert into validation(run,digest) values ('{run}','{digest}');
    grant select,update(reserved,slot,closed) on validation to {name}_worker;
    create view validation_totals as select run,reserved,36 as ceiling,closed,
        (select coalesce(sum(measured),0) from research.usage where run=v.run) measured
        from research.validation v where exists(select 1 from research.runs r where r.id=v.run
            and r.workspace=nullif(current_setting('app.workspace',true),'')::uuid);
    grant select on validation_totals to {name}_reader;
    commit;
    """)


if __name__=="__main__":
    assert store.DB=="bb_s3"
    from app.research.validation import inputs, ledger
    raw=inputs().read_bytes()
    with store.tx(worker=True) as db:
        ledger(db,None,0)
    run=uuid4()
    install(UUID(Path("private/s4/run.txt").read_text().strip()),sha256(raw).hexdigest(),run)
    print(run)
