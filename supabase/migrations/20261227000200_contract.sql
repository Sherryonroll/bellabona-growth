-- Local assessment convention: one operator, review due in 24 hours.
alter table crm.task add column assigned_to text not null default 'Assessment operator'
 check (assigned_to='Assessment operator'), add column due timestamptz not null default now()+interval '24 hours';
update crm.task t set due=e.created+interval '24 hours' from crm.enquiry e where e.receipt=t.receipt;

-- Keep the low-level insert routine internal. The public server identity can only
-- invoke this validated entry point. The advisory lock also serializes replay classification.

create function crm.intake(k uuid, b jsonb, estimate jsonb, source_id text default null) returns jsonb
language plpgsql security definer set search_path='' as $$
declare
 p jsonb := b->'plan';
 n int := (p->>'people')::int;
 rate int := (p->>'bps')::int;
 price int := (p->>'cents')::int;
 weeks int := (p->>'weeks')::int;
 d jsonb;
 a int;
 day_meals int;
 daily int[] := '{}';
 weekly int := 0;
 total bigint;
 pilots int[];
 seen boolean;
 r uuid;
begin
 if k is null or b is null or estimate is null or p is null or
    not (p ?& array['people','bps','cents','weeks','days']) or
    n not between 1 and 100000 or rate not between 0 and 10000 or
    price not between 0 and 790 or weeks not between 1 and 52 or
    jsonb_array_length(p->'days')<>5 then raise exception 'invalid'; end if;
 -- Reject additional keys, scalar coercion, JSON nulls and forged routing data.
 if k::text !~ '^[0-9a-f-]{14}4...-[89ab]' or
    jsonb_typeof(b)<>'object' or
    b - array['company','city','email','person','plan','attribution'] <> '{}' or
    jsonb_typeof(b->'company') is distinct from 'string' or
    jsonb_typeof(b->'city') is distinct from 'string' or
    jsonb_typeof(b->'email') is distinct from 'string' or
    jsonb_typeof(b->'person') is distinct from 'string' or
    b->>'company' !~ '^[[:alpha:]][[:alnum:] &.,''’()-]{1,119}$' or
    b->>'city' !~ '^[[:alpha:]][[:alnum:] &.,''’()-]{1,63}$' or
    b->>'person' !~ '^[[:alpha:]][[:alpha:].''’-]*( [[:alpha:]][[:alpha:].''’-]*)+$' or
    split_part(b->>'email','@',1) !~ '^[a-z0-9]([a-z0-9_+.-]{0,62}[a-z0-9])?$' or
    b->>'email' like '%..%' or
    jsonb_typeof(b->'attribution') is distinct from 'object' or
    not ((b->'attribution') ?& array['creative','source','medium','campaign']) or
    (b->'attribution') - array['creative','source','medium','campaign'] <> '{}' or
    exists(select from jsonb_each(b->'attribution') where jsonb_typeof(value)<>'string'
        or (value #>> '{}') !~ '^[a-zA-Z0-9_-]{0,48}$') or
    n is null or p is distinct from jsonb_build_object('people',n,'bps',rate,'cents',price,
      'weeks',weeks,'days',p->'days') then raise exception 'invalid fields'; end if;
 for d in select value from jsonb_array_elements(p->'days') loop
   a := (d->>'attendance')::int;
   if a is null or a not between 0 and n or
      d is distinct from jsonb_build_object('attendance',a,'selected',(d->>'selected')::boolean,
      'covered',(d->>'covered')::boolean) or d->>'selected' is null or d->>'covered' is null
      then raise exception 'invalid'; end if;
   day_meals := case when (d->>'selected')::boolean and not (d->>'covered')::boolean
     then (a*rate+5000)/10000 else 0 end;
   daily := array_append(daily,day_meals);
   weekly := weekly+day_meals;
 end loop;
 total := weekly*weeks;
 pilots := array(select i-1 from generate_series(1,5) i where daily[i]>0 order by daily[i] desc,i);
 if total is null or price is null or rate is null or cardinality(daily)<>5 or
    estimate is distinct from jsonb_build_object('daily',daily,'weekly',weekly,'meals',total,
     'prices',array[790,1040],'employer',total*price,'perMeal',array[790-price,1040-price],
     'gross',array[790*total,1040*total],'employee',array[(790-price)*total,(1040-price)*total],
     'pilots',pilots) then raise exception 'invalid estimate'; end if;
 perform pg_advisory_xact_lock(hashtextextended(k::text,0));
 seen := exists(select 1 from crm.enquiry where request_id=k);
 if not seen and not crm.take_slot(source_id) then return '{"limited":true}'::jsonb; end if;
 r := crm.submit(k,b,estimate);
 if r is null then return null; end if;
 return jsonb_build_object('receipt',r,'created',not seen);
end $$;
grant create on schema crm to bb_writer;
alter function crm.intake owner to bb_writer;
revoke create on schema crm from bb_writer;
revoke all on function crm.intake from public,anon,authenticated,service_role;
grant execute on function crm.intake to bb_intake;
