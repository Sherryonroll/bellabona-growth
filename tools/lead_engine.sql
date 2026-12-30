-- New allocations are independent and default closed. Only the local administrator can issue them.
begin;
set search_path=research,pg_catalog;
create table engine_grants (
    id uuid primary key default gen_random_uuid(), workspace uuid not null,
    city text not null, persona text not null, provider text not null check(provider in ('retained','fixture','tavily')),
    operations text[] not null, ceiling int not null check(ceiling between 0 and 649),
    reserved int not null default 0 check(reserved between 0 and ceiling),
    reserve_floor int not null default 100 check(reserve_floor between 100 and 1000),
    max_target int not null check(max_target between 1 and 60),
    expires timestamptz not null, closed boolean not null default false,
    check(provider='tavily' or ceiling=0)
);
alter table engine_grants enable row level security;
create policy scoped on engine_grants using(workspace=nullif(current_setting('app.workspace',true),'')::uuid);
grant select on engine_grants to :reader,:worker;
grant update(reserved,closed) on engine_grants to :worker;
create table engine_reviews (
    workspace uuid not null,run uuid not null, digest text not null,
    created timestamptz not null default now(), primary key(workspace,run,digest),
    foreign key(workspace,run) references runs(workspace,id)
);
alter table engine_reviews enable row level security;
create policy scoped on engine_reviews using(workspace=nullif(current_setting('app.workspace',true),'')::uuid);
grant select,insert on engine_reviews to :reader;
commit;
