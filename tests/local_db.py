"""Explicit local-only acceptance. Run as python -m tests.local_db."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from copy import deepcopy
from collections import Counter

import json
from pathlib import Path
import httpx
import psycopg
from tools.local_db import OUT, psql
import re

URL = 'http://127.0.0.1:54321/functions/v1/intake'
ORIGIN = 'http://127.0.0.1:8787'
payload = dict(id=str(uuid4()), proof='', website='', body=dict(
    company="Demo O'Brien GmbH", city='Nürnberg', person='Lena Beispiel', email='lena@example.org',
    attribution=dict(source='test', medium='', campaign='office', creative='abc'),
    plan=dict(people=120, cents=300, bps=4000, weeks=4,
              days=[dict(attendance=n, selected=i == 1, covered=False)
                    for i, n in enumerate([75,120,105,90,60])])))


def counts():
    return psql("select " + ",".join(f"(select count(*) from crm.{table})" for table in
                                    'company site contact enquiry task activity'.split()))


def run(client):
    def send(data):
        return client.post(URL, json=data)

    assert client.get(URL).status_code == 405
    assert client.post(URL, content='bad').status_code == 415
    assert client.post(URL, json={'x':'a'*8500}).status_code == 413
    assert client.post(URL, json=payload, headers={'origin':'https://example.org'}).status_code == 403
    before = counts()
    for bad in [dict(payload,admin=True),dict(payload,website='spam'),dict(payload,id='bad'),
                dict(payload,body=dict(payload['body'],demo=False)),dict(payload,body=dict(payload['body'],email='no'))]*2:
        assert send(bad).status_code == 422
    assert before == counts()
    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(send,[payload]*20))
    print('20 concurrent',Counter(r.status_code for r in results))
    assert Counter(r.status_code for r in results)=={201:1,200:19}
    receipts = {r.json()['receipt'] for r in results}
    assert len(receipts)==1
    assert send(dict(payload,proof='fresh')).json()['receipt'] in receipts
    changed = deepcopy(payload)
    changed['body']['city']='Berlin'
    assert send(changed).status_code==409
    assert psql(f"""select count(*) from crm.enquiry e join crm.task t using(receipt)
        join crm.activity a on a.task_id=t.id join crm.contact p on p.id=e.contact_id
        join crm.site s on s.id=p.site_id join crm.company c on c.id=s.company_id
        where request_id='{payload['id']}' and estimate->>'employer'='57600' and demo
        and attribution->>'creative'='abc' and t.stage='Pending' and s.people=120""")=='1'
    for _ in range(3):
        assert send(dict(payload,id=str(uuid4()))).status_code==201
    assert [int(a)-int(b) for a,b in zip(counts().split('|'),before.split('|'))]==[4]*6
    print('PASS 4 independent graphs, attribution, replay, conflict and server calculation')
    before = counts()
    # Restrict fault to a single generated request. Always restore the test constraint.
    fault = dict(payload,id=str(uuid4()))
    psql(f"""create function crm.test_fault() returns trigger language plpgsql as $$
        begin if exists(select from crm.enquiry where receipt=new.receipt and request_id='{fault['id']}')
        then raise exception 'test'; end if; return new; end $$;
        create trigger test_fault before insert on crm.task for each row execute function crm.test_fault();""")
    try:
        assert send(fault).status_code==503
        assert counts()==before
    finally:
        psql("drop trigger test_fault on crm.task; drop function crm.test_fault();")
    assert send(fault).status_code==201
    print('PASS forced task failure left all six counts unchanged, recovery succeeded')
    servers = {'bb_operator':(OUT/'operator').read_text(),
               'bb_intake':(OUT/'edge.env').read_text().splitlines()[0].split('=',1)[1]
                 .replace('db:5432','127.0.0.1:54322')}
    for role,dsn in servers.items():
        assert re.fullmatch(rf"postgresql://{role}:[0-9a-f]{{64}}@127[.]0[.]0[.]1:54322/postgres",dsn)
    for role in ['anon','authenticated','service_role','bb_intake','bb_operator']:
        tests = []
        for statement in ['select crm.take_slot(null)', 'delete from crm.enquiry','update crm.task set stage=\'Completed\'',
                          'insert into crm.company(company) values (\'Demo\')'] + (
                [] if role=='bb_operator' else [f'select * from crm.{t}' for t in
                 'company site contact task enquiry activity'.split()]+["select crm.move(null,null,null)"]) + (
                [] if role=='bb_intake' else ["select crm.intake(null,null,null)"]) + ["select crm.submit(null,null,null)"]:
            tests.append(f"""do $$ begin {statement.replace('select ', 'perform ')}; raise exception 'unexpected access';
                exception when insufficient_privilege then null; end $$;""")
        if role in servers:
            with psycopg.connect(servers[role]) as db:
                for probe in tests:
                    db.execute(probe)
                db.rollback()
        else:
            psql(f"begin; set local role {role};" + ''.join(tests) + 'rollback;')
        print('Denied',role,len(tests))
    print('PASS role denial probes')
    # All quota changes, aged records and cleanup tests roll back together.
    receipt = receipts.pop()
    cleanup = Path("tools/expire_demo.sql").read_text().split("begin;",1)[1].split("rollback;")[0]
    cleanup = cleanup.replace(":'receipt'", f"'{receipt}'")
    fixture = json.dumps(payload["body"],ensure_ascii=False).replace("'", "''")
    before = counts()
    probes = f"""
      begin;
      update crm.limits set per_minute=2,per_source=1;
      delete from crm.quota;
      update crm.enquiry set created=now()-interval '31 days' where receipt='{receipt}';
      set local role bb_intake;
      do $$
      declare b jsonb := '{fixture}'; r jsonb := '{{"daily":[0,48,0,0,0],"weekly":48,"meals":192,
       "prices":[790,1040],"employer":57600,"perMeal":[490,740],"gross":[151680,199680],
       "employee":[94080,142080],"pilots":[1]}}'; bad jsonb;
      begin
       foreach bad in array array[b||'{{"admin":true}}'::jsonb,b||'{{"person":"x"}}'::jsonb,
              jsonb_set(b,'{{plan,bps}}','null'),b||'{{"attribution":{{}}}}'::jsonb] loop
        begin
         perform crm.intake(gen_random_uuid(),bad,r);
         raise exception 'unexpected access' using errcode='22000';
        exception when raise_exception then null; end;
       end loop;
       if (crm.intake(gen_random_uuid(),b,r,'source-a')->>'created') is distinct from 'true'
         then raise exception 'first'; end if;
       if (crm.intake(gen_random_uuid(),b,r,'source-a')->>'limited') is distinct from 'true'
         then raise exception 'source'; end if;
       if (crm.intake(gen_random_uuid(),b,r,'source-b')->>'created') is distinct from 'true'
         then raise exception 'other'; end if;
       if (crm.intake(gen_random_uuid(),b,r)->>'limited') is distinct from 'true'
         then raise exception 'global'; end if;
       if (crm.intake('{payload["id"]}',b,r)->>'receipt') is distinct from '{receipt}'
         then raise exception 'replay'; end if;
      end $$;
      reset role;
      {cleanup}
      select count(*) from crm.enquiry where receipt='{receipt}';
      select count(*) from crm.task where receipt='{receipt}';
      rollback;
    """
    assert psql(probes).splitlines()[-2:] == ['0','0']
    assert counts()==before
    print('PASS direct contract, source/global caps, saturated replay, UTC expiry and rollback')


if __name__ == '__main__':
    with httpx.Client(timeout=25,trust_env=False,headers={'origin':ORIGIN}) as client:
        run(client)
