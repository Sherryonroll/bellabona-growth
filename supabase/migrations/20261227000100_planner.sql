-- One assessment workspace per isolated database. No client-facing schema.
create role bb_writer nologin;
create role bb_intake login connection limit 8;
create role bb_operator login connection limit 5;
grant bb_writer to postgres;
create schema crm;
revoke all on schema crm from public, anon, authenticated, service_role;
grant usage on schema crm to bb_intake, bb_operator, bb_writer;
create type crm.stage as enum ('Pending','In review','Completed');

create table crm.company (
 id uuid primary key default gen_random_uuid(),
 company varchar(120) not null check(length(company)>=2)
);
create table crm.site (
 id uuid primary key default gen_random_uuid(),
 company_id uuid not null references crm.company on delete cascade,
 city varchar(64) not null check(length(city)>=2),
 people integer not null check(people between 1 and 100000)
);
create table crm.contact (
 id uuid primary key default gen_random_uuid(),
 site_id uuid not null references crm.site on delete cascade,
 person varchar(90) not null check(length(person)>=3),
 email varchar(120) not null check(email ~ '^[a-z0-9._+-]+@example[.](org|net|com)$')
);
create table crm.enquiry (
 receipt uuid primary key default gen_random_uuid(),
 request_id uuid unique not null,
 fingerprint bytea not null check(octet_length(fingerprint)=32),
 contact_id uuid not null references crm.contact on delete cascade,
 demo boolean not null default true check(demo),
 version text not null default 'planner-v1' check(version='planner-v1'),
 plan jsonb not null check(jsonb_array_length(plan->'days')=5 and pg_column_size(plan)<4096),
 estimate jsonb not null check(jsonb_typeof(estimate)='object' and pg_column_size(estimate)<2048),
 attribution jsonb not null check(jsonb_typeof(attribution)='object' and pg_column_size(attribution)<1024),
 created timestamptz not null default now()
);
create index recent on crm.enquiry(created desc,receipt);
create table crm.task (
 id uuid primary key default gen_random_uuid(),
 receipt uuid unique not null references crm.enquiry on delete cascade,
 stage crm.stage not null default 'Pending',
 title text not null default 'Review office lunch enquiry'
);
create table crm.activity (
 id uuid primary key default gen_random_uuid(),
 task_id uuid not null references crm.task on delete cascade,
 stage crm.stage not null,
 created timestamptz not null default clock_timestamp()
);
create index history on crm.activity(task_id,created desc);
create table crm.quota (minute timestamptz primary key, hits int not null check(hits>0));

do $$
declare t text;
begin
 foreach t in array array['company','site','contact','enquiry','task','activity','quota'] loop
   execute format('alter table crm.%I enable row level security',t);
   execute format('create policy internal on crm.%I to bb_writer using (true) with check (true)',t);
   if t <> 'quota' then
     execute format('create policy console on crm.%I for select to bb_operator using (true)',t);
   end if;
 end loop;
end $$;
revoke all on all tables in schema crm from public, anon, authenticated, service_role;
grant select on crm.company,crm.site,crm.contact,crm.enquiry,crm.task,crm.activity to bb_operator;
grant select,insert on all tables in schema crm to bb_writer;
grant update(stage) on crm.task to bb_writer;
grant update,delete on crm.quota to bb_writer;

-- Narrow definer entry points. Owner cannot log in, bypass RLS or change schema.
create table crm.limits (
 singleton boolean primary key default true check(singleton),
 per_minute int not null check(per_minute between 1 and 120),
 per_source int not null check(per_source between 1 and 30)
);
insert into crm.limits(per_minute,per_source) values (120,10);
alter table crm.limits enable row level security;
create policy internal on crm.limits for select to bb_writer using (true);
grant select on crm.limits to bb_writer;
alter table crm.quota drop constraint quota_pkey, add column bucket text not null default 'global',
 add primary key(minute,bucket);

create function crm.take_slot(source_id text) returns boolean language plpgsql security definer set search_path='' as $$
declare
 stamp timestamptz := date_trunc('minute',clock_timestamp());
 caps crm.limits;
 key text;
 n int;
begin
 select * into strict caps from crm.limits;
 delete from crm.quota where minute < stamp-interval '2 minutes';
 -- Lock the global bucket before any source-specific row. Store only minute-bound digests.
 insert into crm.quota(minute,hits) values(stamp,1)
 on conflict(minute,bucket) do update set hits=crm.quota.hits+1
 where crm.quota.hits<caps.per_minute returning hits into n;
 if not found then return false; end if;
 if source_id is not null then
   key := encode(sha256(convert_to(extract(epoch from stamp)::text||source_id,'UTF8')),'hex');
   insert into crm.quota values(stamp,1,key)
   on conflict(minute,bucket) do update set hits=crm.quota.hits+1
   where crm.quota.hits<caps.per_source returning hits into n;
   if not found then
     update crm.quota set hits=hits-1 where minute=stamp and bucket='global';
     return false;
   end if;
 end if;
 return true;
end $$;
create function crm.submit(k uuid, b jsonb, result jsonb) returns uuid
language plpgsql security definer set search_path='' as $$
declare
 h bytea := sha256(convert_to(b::text,'UTF8'));
 old crm.enquiry;
 c uuid;
 s uuid;
 p uuid;
 r uuid;
 t uuid;
begin
 if k is null or b is null or result is null or pg_column_size(b)>8192 then raise exception 'invalid'; end if;
 perform pg_advisory_xact_lock(hashtextextended(k::text,0));
 select * into old from crm.enquiry where request_id=k;
 if found then
   if h<>old.fingerprint then return null; end if;
   return old.receipt;
 end if;
 insert into crm.company(company) values(b->>'company') returning id into c;
 insert into crm.site(company_id,city,people) values(c,b->>'city',(b->'plan'->>'people')::int) returning id into s;
 insert into crm.contact(site_id,person,email) values(s,b->>'person',b->>'email') returning id into p;
 insert into crm.enquiry(request_id,fingerprint,contact_id,plan,estimate,attribution)
 values(k,h,p,b->'plan',result,b->'attribution') returning receipt into r;
 insert into crm.task(receipt) values(r) returning id into t;
 insert into crm.activity(task_id,stage) values(t,'Pending');
 return r;
end $$;

create function crm.move(k uuid, expected crm.stage, target crm.stage) returns boolean
language plpgsql security definer set search_path='' as $$
begin
 if not ((expected='Pending' and target='In review') or (expected='In review' and target='Completed')) then return false; end if;
 update crm.task set stage=target where id=k and stage=expected;
 if not found then return false; end if;
 insert into crm.activity(task_id,stage) values(k,target);
 return true;
end $$;
grant create on schema crm to bb_writer;
alter function crm.submit owner to bb_writer;
alter function crm.take_slot owner to bb_writer;
alter function crm.move owner to bb_writer;
revoke create on schema crm from bb_writer;
revoke all on all functions in schema crm from public, anon, authenticated, service_role;

grant execute on function crm.move to bb_operator;
