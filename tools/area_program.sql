-- Separate stage grants. The prior singleton, reservations and proofs remain immutable.
begin;
set search_path=research,pg_catalog;
create table regional_orders (
 phase text primary key check(phase in ('A','B','C','D','E')),
 id uuid not null unique references engine_grants, workspace uuid not null, identity text not null,
 config jsonb not null, source text not null, created timestamptz not null default now(), deadline timestamptz not null,
 state text not null default 'waiting', seen timestamptz, blocker text not null default 'Waiting for protected worker.',
 check(deadline>created and deadline<=created+interval '2 hours')
);
create table regional_requests (
 ticket bigint primary key references usage, workspace uuid not null, run uuid not null references regional_orders(id),
 unit text not null, units int not null check(units in (1,2)), body jsonb not null, dispatched timestamptz
);
create table regional_balances (
 workspace uuid not null, run uuid not null references regional_orders(id), at timestamptz not null default clock_timestamp(), info jsonb not null
);
do $$
declare t text;
begin
 foreach t in array array['regional_orders','regional_requests','regional_balances'] loop
  execute format('alter table research.%I enable row level security',t);
  execute format('create policy owned on research.%I using (workspace = nullif(current_setting(''app.workspace'',true),'''')::uuid)',t);
 end loop;
end $$;
grant select on regional_orders,regional_balances to :reader,:worker;
grant update(state,seen,blocker) on regional_orders to :worker;
grant select,insert on regional_requests to :worker;
grant update(dispatched) on regional_requests to :worker;
grant insert on regional_balances to :worker;
commit;
