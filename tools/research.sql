-- Local dedicated database only. Bootstrap supplies two restricted role identifiers.
begin;
revoke create on schema public from public;
create schema research;
set search_path = research, pg_catalog;
create table runs (
 id uuid primary key default gen_random_uuid(), workspace uuid not null,
 request uuid not null, campaign text not null, revision text not null, config jsonb not null,
 state text not null default 'queued' check(state in ('queued','running','paused','completed','partial','failed','cancelled','review')),
 created timestamptz not null default now(), unique(workspace, request),
 unique(workspace,id)
);
create unique index one_active on runs(workspace,campaign) where state in ('queued','running','paused');
create index history on runs(workspace,created desc);
create table jobs (
 id bigint generated always as identity primary key, workspace uuid not null, run uuid not null,
 unit text not null, state text not null default 'queued' check(state in ('queued','running','completed','partial','failed','cancelled','review')),
 attempts int not null default 0, token uuid, expires timestamptz,
 due timestamptz not null default now(), message text not null default '',
 foreign key(workspace,run) references runs(workspace,id), unique(run,unit)
);
create index available on jobs(due,id) where state in ('queued','running');
create table companies (
 workspace uuid not null, run uuid not null, identity text not null, profile jsonb not null,
 primary key(run,identity), unique(workspace,run,identity),
 foreign key(workspace,run) references runs(workspace,id)
);
-- Immutable evidence bundles. Each field references an excerpt in the same site snapshot.
create table snapshots (
 id bigint generated always as identity primary key, workspace uuid not null, run uuid not null,
 identity text not null, document jsonb not null, created timestamptz not null default now(),
 foreign key(workspace,run,identity) references companies(workspace,run,identity),
 unique(workspace,run,id), unique(run,identity)
);
create table reviews (
 id bigint generated always as identity primary key, workspace uuid not null, run uuid not null,
 snapshot bigint not null, field text not null, decision text not null, note text not null,
 created timestamptz not null default now(), request uuid not null,
 foreign key(workspace,run,snapshot) references snapshots(workspace,run,id), unique(workspace,request)
);
create index review_history on reviews(workspace,run,snapshot,id);
create table budget (
 singleton boolean primary key default true check(singleton), reserved int not null default 0,
 ceiling int not null default 30 check(ceiling between 0 and 150),
 check(reserved between 0 and ceiling), calls int not null default 0, hits int not null default 0,
 blocked_until timestamptz
);
insert into budget default values;
create table usage (
 id bigint generated always as identity primary key, run uuid not null references runs(id),
 digest text not null, attempt int not null, endpoint text not null,
 created timestamptz not null default now(), status text not null default 'uncertain',
 measured int, response jsonb, elapsed int, unique(run,digest,attempt)
);
create view totals as select reserved,ceiling,hits,calls,(select coalesce(sum(measured),0) from research.usage) measured from research.budget;
grant usage on schema research to :reader, :worker;
grant select on totals, runs,jobs,companies,snapshots,reviews to :reader;
grant insert on runs,jobs,reviews to :reader;
grant update(state) on runs to :reader;
grant update(state,token) on jobs to :reader;
grant usage on all sequences in schema research to :reader, :worker;
grant select,insert,update on jobs,runs,usage,budget,companies to :worker;
grant select,insert on snapshots to :worker;
grant select on totals to :worker;
do $$
declare t text;
begin
 foreach t in array array['runs','jobs','companies','snapshots','reviews'] loop
  execute format('alter table research.%I enable row level security',t);
  execute format('create policy scoped on research.%I using (workspace = nullif(current_setting(''app.workspace'',true),'''')::uuid)',t);
 end loop;
end $$;
create policy queue on jobs to :worker using(true);
create policy campaign on runs to :worker using(true);
commit;
