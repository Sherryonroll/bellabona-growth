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

### S2a · Database trust and recovery

The approved intake destination is `aws-1-eu-west-1.pooler.supabase.com:6543/postgres`.
Use only `bb_intake.ksfgaolfkfsrhaswmrra`, the exact origin
`https://bellabona-lunch-planner.pages.dev` and the platform deployment ID. Leave
`BB_LOCAL` unset, including empty values. The session pooler on 5432 remains separate.

Deno 2.5.6's default roots rejected the transaction pooler issuer. The Edge entry point
imports the public PEM from `database-ca.mjs` as a static dependency. The connection
factory pins the exact PEM before passing it to Postgres.js 3.4.7 through `ssl.ca`.
It verifies the peer and server name. There is no global trust change or extra trust
for Siteverify. An absent module prevents startup. A malformed or substituted root
fails configuration. Connection failures return a generic 503 through the handler.
Only the existing isolated Compose tuple permits a plaintext local connection.

- [Supabase SSL instructions](https://supabase.com/docs/guides/platform/ssl-enforcement)
  and [reviewed CLI certificate](https://github.com/supabase/cli/blob/b42c8917509717ebfa434c47cdb520ad511d306b/apps/cli/src/command-internal/supabase-ca-templates/prod-ca-2021.ts).
- Supabase Root 2021 CA, self-issued and self-signed, CA true. Valid from
  2021-04-28 10:56:53 UTC through 2031-04-26 10:56:53 UTC.
- SHA-256 of DER is `807025ad50d4ed219d2c9c7d299c004f824eb00cf7f65afef607d07b72e6cafa`.
  SHA-256 of LF PEM with one final newline is `700723581420dd1ac98fd7e9ac529f0ef210eadcaf87fc868a3ad7d114c2f3b7`.

Run from the repository root with the prepared Compose module cache. The timeout
case uses a stalled loopback peer. The negative case contacts only the approved
pooler with synthetic credentials. Expect issuer and hostname rejection. A change
to the default chain requires investigation. Never rely on a socket event alone.

```powershell
node --test tests/intake.mjs
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools/package_planner.py --review
$mounts = @('--mount','type=volume,source=bb-s2-safe_modules,target=/deno-dir,readonly',
  '--mount',"type=bind,source=$PWD\supabase\functions,target=/project/supabase/functions,readonly",
  '--mount',"type=bind,source=$PWD\tests\database_tls.mjs,target=/project/tests/database_tls.mjs,readonly")
$probe = @('denoland/deno:alpine-2.5.6','deno','run','--cached-only','--allow-env','--allow-read',
  '--allow-net=127.0.0.1,aws-1-eu-west-1.pooler.supabase.com:6543','/project/tests/database_tls.mjs')
docker run --rm --network none @mounts @probe timeout
docker run --rm @mounts @probe negative
```

For an authorized read-only check, use a private shell without tracing or transcript
recording. Supply the existing Windows user's encrypted intake credential through
stdin only. The probe verifies the returned role, database and four-second timeout.

```powershell
Add-Type -AssemblyName System.Security
$file = Resolve-Path private/hosted-s2/intake.dpapi
$bytes = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($file.Path),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
try {
  $pw = [BitConverter]::ToString($bytes).Replace('-','').ToLowerInvariant()
  ('postgresql://bb_intake.ksfgaolfkfsrhaswmrra:' + $pw + '@aws-1-eu-west-1.pooler.supabase.com:6543/postgres') | docker run --rm -i @mounts @probe authenticated
} finally {
  [Array]::Clear($bytes,0,$bytes.Length)
  Remove-Variable pw -ErrorAction SilentlyContinue
}
```

Before rotation or at least 90 days before expiry, compare the current provider
download with an independent official source. Check CA constraints, signature,
dates and DER digest. Review the PEM, pin and test fingerprint together. Re-run
the probes and bundle the actual entry point in a disposable Deno container.
Check the full PEM is present and absent from both public outputs. A changed
module changes the Edge digest and requires fresh approval. Rehearse on the hosted
runtime under separate authorization before accepting traffic. On failure keep
intake offline. Restore only a previously verified, still-trusted version if one
exists and rollback is approved. Otherwise rotate forward. Never weaken validation
or undo the database migrations to recover from TLS failure.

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
