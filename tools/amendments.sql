-- Additive migration. Original decisions, tasks and receipts remain immutable.
create table amendments (
    workspace uuid not null, campaign uuid not null, id uuid not null,
    version integer not null check (version > 0),
    request uuid unique not null, fingerprint text not null,
    reviewed timestamptz not null default clock_timestamp(),
    status text not null, payload bytea not null,
    primary key(id,version),
    foreign key(workspace,campaign,id) references cases(workspace,campaign,id)
);
alter table amendments enable row level security;
create policy scoped on amendments to s7_role using
    (workspace=current_setting('app.workspace')::uuid and campaign=current_setting('app.run')::uuid)
    with check (workspace=current_setting('app.workspace')::uuid and campaign=current_setting('app.run')::uuid);
-- Delete only through the existing consent withdrawal path.
grant select,insert,delete on amendments to s7_role;
