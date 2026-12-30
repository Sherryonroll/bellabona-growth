-- One lifetime allocation for the recovery database. No client can create or reset it.
begin;
set search_path=research,pg_catalog;
create function engine_identity() returns text language sql stable security definer
 set search_path=pg_catalog as 'select system_identifier::text from pg_catalog.pg_control_system()';
revoke all on function engine_identity() from public;
grant execute on function engine_identity() to :reader,:worker;
create table engine_pilot (
 singleton boolean primary key default true check(singleton),
 workspace uuid not null, id uuid not null unique references engine_grants,
 policy text not null check(policy='8.2B.1'), identity text not null,
 config jsonb not null, packet text not null, source text not null, billing_confirmed timestamptz not null,
 created timestamptz not null default now(), deadline timestamptz not null,
 state text not null default 'waiting', seen timestamptz, blocker text not null default 'Start the protected worker.',
 check(deadline>created and deadline<=created+interval '2 hours')
);
create table engine_readings (
 workspace uuid not null, run uuid not null references engine_pilot(id),
 at timestamptz not null default clock_timestamp(), info jsonb not null
);
create table engine_calls (
 workspace uuid not null, run uuid not null references engine_pilot(id),
 ticket bigint primary key references usage, unit text not null, body jsonb not null,
 at timestamptz not null default clock_timestamp()
);
do $$
declare t text;
begin
 foreach t in array array['engine_pilot','engine_readings','engine_calls'] loop
  execute format('alter table research.%I enable row level security',t);
  execute format('create policy scoped on research.%I using (workspace = nullif(current_setting(''app.workspace'',true),'''')::uuid)',t);
 end loop;
end $$;
grant select on engine_pilot,engine_readings to :reader,:worker;
grant update(state,seen,blocker) on engine_pilot to :worker;
grant select on engine_calls to :worker;
grant insert on engine_calls,engine_readings to :worker;
commit;
