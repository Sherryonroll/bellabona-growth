# Sprint 2 operator guide

## Local demonstration

From the repository root in Windows PowerShell, use Docker Desktop with Linux containers. Leave the old Supabase CLI project stopped. Its previous gateway used wildcard CORS and its ports were published on all host interfaces even with the loopback bridge default. The project-specific Compose stack uses PostgreSQL 17.12 and Deno 2.5.6 running the same intake code directly. It does not include Studio, Supabase Auth or the hosted gateway. Local anon, authenticated and service_role are role fixtures. The permissions exercised on them are real PostgreSQL grants and policies.

Use the existing pinned Python and npm environments. On a fresh machine install from the locks first. Confirm no conflicts on 54321, 54322, 8765 and 8787. Then start the isolated project, inspect the two host mappings and check the Windows listeners. Never restart the earlier CLI stack for these checks.

```powershell
.\.venv\Scripts\python.exe tools/local_db.py
docker inspect bb-s2-safe-db-1 bb-s2-safe-intake-1 --format '{{json .HostConfig.PortBindings}}'
Get-NetTCPConnection -State Listen | Where-Object LocalPort -In 54321,54322,54323,8765,8787 | Select-Object LocalAddress,LocalPort
```

Expect 127.0.0.1 only, no Studio. The first launch initializes a new volume and separate random role credentials under ignored private/fix2. Preserve these files with the volume. The original CLI project, its records and older migration copies in private/fix2/old-migrations are separate. The script rejects a changed migration digest on subsequent starts. Keep Docker access private. Do not dump container environments, connection files or launcher contents.

In separate terminals run the static preview and private dashboard. Use fictional details only. Local preview does not apply the Pages headers.

```powershell
.\.venv\Scripts\python.exe -m http.server 8787 --bind 127.0.0.1 --directory planner
```

```powershell
.\.venv\Scripts\python.exe -m app
```

Open both in another terminal once the servers are listening.

```powershell
Start-Process 'http://127.0.0.1:8787/'
Start-Process .\private\open.html
```

1. Check Nürnberg, Tuesday 120, 40%, €3, four weeks. Expect 48 weekly, 192 total, €576 subsidy, €1,516.80–€1,996.80 gross and €940.80–€1,420.80 employee total.
2. Select Wednesday 105 too. Expect 90 weekly, 360 total, €1,080 and €2,844–€3,744 gross. Cover Tuesday for 42 weekly, 168 total and €504. Cover both for zero. Toggle DE/EN without submitting.
3. Uncover Wednesday. Request a plan, use fictional sample data and submit. Search CRM & Enquiries for the receipt. Review the internal task, start review, reload and complete it. Counts reflect the whole filtered database. A task leaving the current filter is acknowledged. The genuine pipeline stays at zero.

Run tests against this local project only. The DB suite creates synthetic records and temporarily adds a fault trigger for one generated request. Run without other writers. The cleanup probe ages only its own fixture inside a rolled-back transaction. The widget and error tests use browser doubles. No Cloudflare traffic is needed.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
node --test tests/intake.mjs
.\.venv\Scripts\python.exe -m tests.local_db
node tests/planner.cjs
$build = .\.venv\Scripts\python.exe tools/package_planner.py --fallback
if ($LASTEXITCODE) { throw 'Build failed' }
node tests/verification.cjs (Split-Path -Leaf ($build.Split(' ')[0]))
node tests/e2e.cjs --live
node tests/review.cjs --live
```

Stop the two Python servers with Ctrl+C, then stop only the isolated Compose project. Do not prune volumes.

```powershell
docker compose -p bb-s2-safe -f compose.yaml stop
```

## Calculation and API

The planner is a standalone static directory. The browser and Edge copies of plan.mjs must match byte for byte. Edit supabase/functions/_shared/plan.mjs first and copy it to planner/ before running tests. The local calculator works without storage, Ollama or FastAPI. V1 accepts 1–100,000 staff, five fixed weekday positions Monday to Friday, attendance 0 through staff, participation 0–10,000 basis points, subsidy 0–790 cents and 1–52 repeated weeks. Untouched attendance scales from the sample ratios. An edited attendance remains explicit.

For a selected uncovered day use floor((attendance × basis points + 5000) / 10000). Multiply the rounded daily sum by weeks. Gross values use 790 and 1040 cents, employee amounts subtract the subsidy from each price. The largest positive counts identify possible pilot days, including ties. The optional comparison shows illustrative participation ten percentage points below and above the current percentage, capped at 0–100% without duplicates. These alternatives never enter the submission. No operational availability, fees or tax effects are assumed.

POST /functions/v1/intake accepts JSON up to 8192 bytes and an exact Origin. OPTIONS supports browser preflight. Fields are id (UUIDv4), proof (transient), website (empty trap), body containing person, company, example-domain email, city, plan and attribution. Plan contains people, bps, cents, weeks and days of attendance, selected and covered. Source, medium, campaign and creative are bounded UTM tags with no client privileges. Use only campaign codes. No analytics or real contact channels. A reserved email does not guarantee that names are fictional.

The function validates, normalizes and recalculates before using bound SQL. PostgreSQL independently checks every estimate, serializes matching request keys with a transaction advisory lock, hashes canonical JSONB excluding proof, and enforces a unique request ID. Same key and payload return the original receipt. A write error rolls back the entire business graph. Quota consumption commits atomically with creation. Confirmed retries return their original receipt even when full. Responses contain only receipt or status. Creation returns 201, replay 200, conflict 409, invalid input 422, quota 429 and temporary storage failure 503. Wrong origin or proof returns 403. Only the unresolved UUID enters session storage. Draft fields stay in the tab and must be re-entered after reload. Manual retry obtains fresh verification. Changing the payload in the active page starts another request.

## Database and trust boundaries

One assessment workspace per dedicated database. The shared inbox is intentionally visible to authenticated sessions of its sole operator. Independent submissions get separate company → site → contact → enquiry snapshots. A company can own many sites. There is no name deduplication. Campaign attribution and version live on the immutable enquiry. Each demo-only enquiry has one task due in 24 hours by local convention and a status history. Pending → In review → Completed uses compare-and-set. These are review records only. Nothing here confirms interest or qualifies a lead.

Both migrations are required. The private crm schema stays outside [Data API exposure](https://supabase.com/docs/guides/api/securing-your-api). Tables have RLS. bb_writer is a non-login role with specific table grants. Fixed-search-path definer functions let bb_intake call only validated creation and let bb_operator read business records and execute the guarded transition. Neither login can write tables directly. The console uses the existing loopback session and CSRF boundary, POST search to avoid contact data in URLs, ten records per page and four concurrent database operations. The Edge pool uses two connections per isolate with an eight-connection login limit. The administrator can configure crm.limits up to 120 new enquiries per minute globally and 30 per verified source (default 10). Buckets older than two minutes are pruned on use. Only a verified Siteverify ephemeral identifier, when present, enables the additional minute-bound digest. The Free setup assumes no such signal. No forwarded IP header is trusted or stored. A shared limit can be exhausted by one caller. This is not a production capacity guarantee.

## Release and recovery

See [hosted acceptance report and approval gates](hosted-checks.md). Never publish planner/ directly. Run tools/package_planner.py with --review for input digests, --fallback for the calculator only, or --enabled after hosted checks and manual attestation. Only reviewed fingerprinted directories under ignored output/ are eligible. No hosted acceptance is claimed.

The assessment operator manually reviews stored demo data after 30 days. tools/expire_demo.sql expects a single psql receipt UUID variable. It sets UTC, checks the 720-hour threshold, requires the demo flag and refuses shared graphs. It rolls back even if a candidate is found. Review the company ID and dependent rows, recheck the target and obtain separate approval for actual removal. Protect backups and screenshots. No automated erasure is promised.
