# Hosted assessment release record

Status pending. Copy into ignored private/fix2 before filling in dates, reviewer, approved artifact SHA-256, Edge version, test receipt and pass/fail evidence. Never record passwords, tokens, contact fields or raw request bodies. Keep the planner in calculator-only mode until the gates below are met.

## 1. Hosted PostgreSQL approval

- Verify organization shaheer, project bellabona-growth, ref ksfgaolfkfsrhaswmrra, eu-west-1, PostgreSQL 17 and free tier. Check existing migration history, schema and role collisions. Stop on divergence. Protect a logical backup, role inventory and an isolated restore rehearsal. Never assume point-in-time recovery.
- On a fresh target only, review and apply the two SQL files in timestamp order under the authorized migration owner postgres. Keep intake offline. Do not run tools/local_db.py on hosted data. This fresh baseline supersedes the earlier local-only prototype. If any earlier version exists, prepare an independently reviewed forward migration.
- Verify crm is absent from exposed Data API schemas in project settings. Keep the public schema empty of CRM objects. Run these read-only inventory queries with the approved administrator. Expect eight RLS tables owned by postgres, four definer functions owned by bb_writer with empty search paths, no broad execution grants and no privileged runtime memberships.

```sql
select current_setting('server_version'),current_user;
select relname,relrowsecurity,pg_get_userbyid(relowner)
from pg_class where relnamespace='crm'::regnamespace and relkind='r';
select proname,pg_get_userbyid(proowner),prosecdef,proconfig,proacl
from pg_proc where pronamespace='crm'::regnamespace;
select rolname,rolcanlogin,rolsuper,rolcreaterole,rolcreatedb,rolbypassrls,rolconnlimit
from pg_roles where rolname in ('bb_writer','bb_operator','bb_intake');
select r.rolname,has_schema_privilege(r.oid,'crm','usage'),p.proname,
       has_function_privilege(r.oid,p.oid,'execute')
from pg_roles r cross join pg_proc p
where p.pronamespace='crm'::regnamespace
and r.rolname in ('bb_intake','bb_operator','anon','authenticated','service_role');
select r.rolname,c.relname,has_table_privilege(r.oid,c.oid,'SELECT') as can_read,
       has_table_privilege(r.oid,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE') as can_write
from pg_roles r cross join pg_class c
where c.relnamespace='crm'::regnamespace and c.relkind='r'
and r.rolname in ('bb_intake','bb_operator','anon','authenticated','service_role');
```

- Acceptance requires bb_intake to execute only intake, bb_operator to execute only move and read six business tables, and no direct table writes for either. Both must lack writer membership. Test role-specific reads and execution denials in rollback transactions. Verify anonymous Data API requests with the crm profile cannot read records. Confirm anonymous private console requests return 401 and missing CSRF returns 403.

## 2. Restricted runtime setup approval

- Set independent random passwords through secure administration. Neither URL may use postgres or service_role. Use the actual Ireland Supavisor hostname from Connect. These drivers expect the aws-N-eu-west-1.pooler.supabase.com hostname pattern. Stop for review on a different host.
- FastAPI alone gets BB_OPERATOR_URL using postgresql, username bb_operator.<ref>, session pooler port 5432, database postgres and exactly ?sslmode=verify-full. Use system trusted roots. No local-to-remote forwarding. No query logging.
- Edge secret BB_DATABASE_URL uses postgresql, username bb_intake.<ref>, transaction pooler port 6543, database postgres, no query parameters. The client sets servername and rejectUnauthorized, with prepared statements disabled. Set role statement timeouts through secure administration and verify with each runtime login. Verify actual TLS chain, expected hostname, absence of TLS overrides, fail-closed wrong-host/untrusted-CA tests and session identity from the connecting clients. Confirm transaction pooler behavior with a single fictional submission and replay. No user-session state should be required.
- Review Edge, PostgreSQL and gateway errors for data leakage using fictional inputs only. Name an operator to manually review demo records older than 720 hours, including backups and private captures. No automatic expiry.

## 3. Pages and Turnstile setup approval

Reserve one exact HTTPS Pages hostname using Direct Upload. Keep Git integration disabled. Register only the intended widget hostname. Public configuration contains the production site key, never the secret. Store BB_TURNSTILE_SECRET and BB_ORIGIN in Supabase secrets. BB_ORIGIN is an exact HTTPS origin without a trailing slash. BB_LOCAL must be absent. No paid features required.

## 4. Edge deployment and rehearsal approval

Deploy intake with its shared module and JWT verification disabled for this endpoint only. Confirm deployment identity and Siteverify hostname/action. Use an authorized private rehearsal browser at the approved origin, with a locally intercepted static preview if required. Do not enable the public form yet. Verify missing, blocked, expired, reused and valid proofs. Confirm a fresh challenge on retry. Do not log tokens. The previous CLI gateway returned wildcard CORS. Compose tests bypass that gateway. Test the actual hosted gateway before enabling intake.

| Case | Expected status and headers | Observed |
|---|---|---|
| Authorized OPTIONS | 204, exact origin, POST and content-type allowed | Pending |
| Authorized POST, same ID replay, changed payload | 201, 200 same receipt, 409 | Pending |
| Other, absent or null Origin on POST and OPTIONS | 403, no allow-origin | Pending |
| Invalid shape or excessive bytes | 422 or 413, exact allowed origin | Pending |
| Missing or rejected proof | 403, exact allowed origin | Pending |
| Quota exhausted | 429, Retry-After visible | Pending |
| Storage unavailable | 503, no sensitive details | Pending |

Use controlled isolated rehearsal fixtures for limit and outage cases. Do not load test or disrupt live hosted storage. Record any gateway differences as open issues. Stop if response policy is broader than approved.

## 5. Static release approval

Run the packaging tool with --review. After independent evidence sign-off, the operator records the approved configuration in ignored private/fix2/approval.json. This is a manual attestation bound to current source digests. It cannot prove live service configuration by itself.

```json
{
  "origin": "https://<approved-name>.pages.dev",
  "endpoint": "https://ksfgaolfkfsrhaswmrra.supabase.co/functions/v1/intake",
  "siteKey": "<public-production-site-key>",
  "source": "<source-digest>",
  "edge": "<edge-digest>",
  "checks": {"database":false,"tls":false,"turnstile":false,"cors":false,"logging":false,"permissions":false,"retention":false}
}
```

Only mark evidence-backed checks true. Build with --enabled, review resulting directory, CSP and SHA-256 and obtain separate publication approval. Upload only that specific output folder. Inspect live HTTPS, CSP, assets and challenge loading.

## 6. Independent acceptance and recovery

With the operator laptop off, use another device to calculate, submit a fictional enquiry and replay the key with fresh proof. Reopen Growth OS and verify the receipt, exactly one task, campaign attribution and zero qualification. Verify anonymous denial and record evidence.

On failure suspend intake, publish the reviewed calculator-only fallback if authorized, preserve receipts and reconcile by original key. Roll back to a known deployment when available. Repair SQL forward using a verified isolated restore. Rotate affected credentials and rerun checks. Never reset a linked or hosted database.
