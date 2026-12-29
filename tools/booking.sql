-- One calendar per scoped simulation campaign. UTC half-hour cells never overlap.
create table cases (
    workspace uuid not null, campaign uuid not null, id uuid primary key,
    source text not null, revision uuid not null, request uuid not null unique,
    created timestamptz not null default clock_timestamp(), expires timestamptz not null,
    payload bytea, unique(workspace,campaign,source),
    unique(workspace,campaign,id)
);
create table appointments (
    workspace uuid not null, campaign uuid not null, id uuid primary key,
    booking uuid unique not null, starts timestamptz not null,
    zone text not null default 'Europe/Berlin' check(zone='Europe/Berlin'),
    kind text not null check(kind in ('Demo','Tasting')),
    check(mod(extract(epoch from starts),1800)=0),
    unique(workspace,campaign,starts),
    foreign key(workspace,campaign,id) references cases(workspace,campaign,id)
);
create table outcomes (
    workspace uuid not null, campaign uuid not null, id uuid primary key,
    status text not null, summary bytea not null, reviewed timestamptz not null default clock_timestamp(),
    simulation boolean not null default true check(simulation),
    qualified boolean not null default false check(not qualified),
    foreign key(workspace,campaign,id) references cases(workspace,campaign,id)
);
create table tasks (
    workspace uuid not null, campaign uuid not null, id uuid primary key,
    action text not null, foreign key(workspace,campaign,id) references cases(workspace,campaign,id)
);
create table activity (
    workspace uuid not null, campaign uuid not null, id uuid not null,
    event text not null, created timestamptz not null default clock_timestamp(),
    primary key(id,event), foreign key(workspace,campaign,id) references cases(workspace,campaign,id)
);
create table receipts (
    workspace uuid not null, campaign uuid not null, id uuid primary key,
    request uuid unique not null, fingerprint text not null,
    foreign key(workspace,campaign,id) references cases(workspace,campaign,id)
);
do $policy$
declare t text;
begin
    foreach t in array array['cases','appointments','outcomes','tasks','activity','receipts'] loop
        execute format('alter table %I enable row level security',t);
        execute format('create policy scoped on %I to s7_role using
            (workspace=current_setting(''app.workspace'')::uuid and campaign=current_setting(''app.run'')::uuid)
            with check (workspace=current_setting(''app.workspace'')::uuid and campaign=current_setting(''app.run'')::uuid)',t);
    end loop;
end $policy$;
grant select,insert on all tables in schema booking to s7_role;
grant update(payload,revision) on cases to s7_role;
grant delete on appointments,outcomes,tasks to s7_role;
