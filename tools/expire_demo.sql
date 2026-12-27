-- Administrator review only. Bind one receipt through psql -v receipt=... .
-- Default dry run. Verify affected identity and counts before approving a commit.
begin;
set local timezone='UTC';
set local lock_timeout='2s';
set local statement_timeout='5s';
with target as (
 select c.id from crm.company c
 join crm.site s on s.company_id=c.id
 join crm.contact p on p.site_id=s.id
 join crm.enquiry e on e.contact_id=p.id
 where e.receipt=:'receipt'::uuid and e.demo and e.created < now()-interval '720 hours'
 and not exists(select from crm.site where company_id=c.id and id<>s.id)
 and not exists(select from crm.contact where site_id=s.id and id<>p.id)
 and not exists(select from crm.enquiry where contact_id=p.id and receipt<>e.receipt)
)
delete from crm.company where id in (select id from target) returning id;
rollback;
