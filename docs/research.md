# Private Lead Intelligence · S3 and S4

Run only on this Windows workstation. S4 adds commercial priorities and private CSVs. It has no outreach, calendar, publishing or CRM write. Every research result contributes zero genuine interest. Real names, results, credentials, private links and screenshots stay outside Git.

**Current override** — See [S4 commercial operations](commercial.md). The S3 setup and allowance notes below describe earlier checkpoints. The S3 allowance is exhausted and both S4 allocations are closed. Use only the private application for review. Do not start a worker.

## Start and stop

From the repository root in Windows PowerShell, check that Docker Desktop uses the local desktop-linux context and the existing paired Compose volume. The local DB must be `bb-s2-safe-db-1` on 127.0.0.1 port 54322. Use the existing volume. If the stack was stopped, start only its database. Never recreate the paired volume to troubleshoot a connection.

```powershell
docker --context desktop-linux compose -p bb-s2-safe up -d --no-recreate db
.\.venv\Scripts\python.exe -B tools\research_db.py
ollama ps
```

Setup is already complete here. The setup command creates missing dedicated resources and checks the ledger on repeat. It does not initialize a hosted service. Keep the existing private DPAPI file at `private\s3-preflight\tavily.dpapi`. A CLI login does not authenticate Python. Never print keys or paste them into commands.

Start the normal application in terminal A. Port 8768 keeps the existing 8765 launcher intact. The persistent workspace requires the operator file created by local database setup.

```powershell
$env:GROWTH_PORT = '8768'
.\.venv\Scripts\python.exe -B -m app
```

Open the matching file in an isolated browser profile in terminal B.

```powershell
Start-Process .\private\open-research-8768.html
```

Choose **Lead Intelligence** after authentication. The local URL is http://127.0.0.1:8768/research. The launcher contains a random proof. Never share it. The cookie expires in one hour. The ordinary `open-8768.html` starts a new isolated workspace. At the default 8765 omit both the environment override and filename suffix. Only start one process on each port. Use Ctrl+C to stop this instance. To remove the override in the same terminal run `Remove-Item Env:GROWTH_PORT`.

The earlier 8767 walkthrough used the same application factory with an isolated test launcher to avoid replacing an existing operator’s files. The normal entry point now generates separate filenames per port. No test server, key, model or worker is needed for saved research. The browser test checked 401 before sign-in, a fresh empty session and the persisted operator view on 8768.

Only for separately intended live work, start the worker in terminal C. It runs queued jobs and can consume credits. The operator's Windows account unwraps the DPAPI key in memory and pipes it directly to the worker. No browser key or shell argument is used.

```powershell
powershell.exe -NoProfile -File .\tools\research_worker.ps1
```

Use Ctrl+C in C and A to stop owned processes. Pause first and wait for active requests to settle where possible. Do not stop the shared database, planner or unrelated containers. The switch `-Drain` processes currently ready jobs and exits. A delayed or orphaned unit may need the continuous worker for recovery. `-FirstFive` limits claims to discovery and the first five jobs by insertion order per run. It is not a budget switch.

## Two-minute check without spend

1. Open the private research launcher, leave the worker off and choose Nuremberg with Office Manager. Verify 12 screened records. Filter by verified location, then clear the filter.
2. Open a row with Enter. Inspect a cited statement, publication status, Berlin display time and model outcome. Escape closes the drawer. Do not confirm a role without checking the employer and currency.
3. Switch to Munich, then return to Nuremberg. Each selection reads only that market and persona. The preview contained no accepted companies. Reload and verify the original records remain. Do not click Discover during a no-spend demo.

## Persistence, safety and recovery

- `tools/research_db.py` applies `tools/research.sql` and the additive snapshot edition and run screening migrations only in local databases `bb_s3` and `bb_s3_stage`. Credentials in their ignored private subfolders belong to different non-owner reader and worker roles. Keep the volume and matching private files together. Never point the operator at the hosted pooler. Neither CRM migrations nor hosted permissions change.
- FastAPI uses the existing session, exact origin, CSRF, CSP and loopback boundary. The session supplies the workspace. Transaction-local scope and row policies protect browser queries. The worker can claim queued jobs across workspaces. Company and evidence operations require the claimed workspace. Budget totals are installation-wide. The current model is one trusted local operator, not shared tenancy.
- A run pins the city, persona, revision, radius, staff minimum, language, freshness, target and policy version. A fresh request creates its own evidence history. Previously recorded runs are selected explicitly in the city and persona history. Changing the buyer does not copy reviewed roles to another persona. The S1 lab and genuine qualification stay separate.
- A short skip-locked claim issues a 90-second lease. Heartbeats run every 20 seconds. A stale token cannot commit. Up to two lanes share the worker lock. Interactive inference has priority between generations via OS file locks. Local AI proposes claims from bounded first-party passages. The validator checks source, quote, employer, scope, value, date and wording. A proposal can add a separately verified responsibility clause. Abstention cannot cancel supported facts. Rejections and correction notes are append-only and refer to an exact snapshot. Corrections can reject one claim and confirm a better cited alternative. Free text never replaces a fact automatically.
- The worker uses HTTPX with [Tavily Search](https://docs.tavily.com/documentation/api-reference/endpoint/search) and [Extract](https://docs.tavily.com/documentation/api-reference/endpoint/extract). It never directly crawls result URLs. Basic searches and batches of at most five URLs each reserve one credit. Exact same-run requests use the ledger cache. An explicit recovery child can reuse successful searches for seven days from its own parent with matching configuration and workspace. A timeout retains its reservation. Rate limits defer dispatch. Isolate faults by checking the job message, worker terminal and local service status. No-account, credential, service and budget gaps cannot turn into synthetic results.
- The hard S3 ledger maximum is 150 across all runs. Initial ceiling 30, expansion 105, verification 135. The first review had 107 reserved and 91 reported. FIX S3 ended at 134 reserved and 113 reported. No ledger reset. One reservation remains at the current gate and 16 under the absolute cap. Per-response credits and [account usage](https://docs.tavily.com/documentation/api-reference/endpoint/usage) disagree. The last observed account/key gap plus the initial probe imply a cautious balance of 862. Never authorize a batch from that estimate alone. Stop on plan changes, unavailable balance or the protected floor of 848. Guard or rate-limit failures can consume reservations even without a dispatched search.
- The worker keeps bounded excerpts locally. Search is a clue. A professional needs a current first-party relationship. The buyer and authority labels require separate evidence. The staff minimum uses only supported lower bounds, including an explicit local subset. Approximations and upper bounds cannot prove eligibility. A whole-site count requires site scope. The model has no write access. Contradictions require evidence review. Check the source, the model outcome and the commercial blocker separately.
- Discovery combines employer and event queries. An article can suggest a legal entity for independent domain resolution. Audit entries are source matches and may repeat an employer. A fresh preview stops after one query. A directory, a group or a location page alone cannot establish fit. Nearby distances rely on explicit wording. This is not a geocoded boundary check.
- Recovery is an explicit operator action. `python -m app.research.recovery PARENT_UUID` forks a completed run once and replays its scoped cached pages without a provider. The optional local field plan uses `recovery.schedule` followed by the worker with `-Run CHILD_UUID -Drain`. Each focused pass is one-time. Omit these steps for review. Original, cached, targeted and separately reviewed public-source editions are distinct. A later source check cannot be reproduced from the provider cache alone.
- The original result and the new review are preserved privately under `private/research/`, `private/s3-fix/` and `private/s3-final/`. Review retention manually. Keep all three outside Git and public builds. The latter holds the pre-repair archive and database backup, causal ledger, comparison, frozen evaluation outputs, evidence and exact manifest.

## Reproducible checks

Run serially with no staging worker. The staging integration scripts deliberately mutate only synthetic test data and counters. They use mocked HTTP transports. Use a fresh isolated staging database or the paired stage database with no unfinished jobs. Never point them at live research.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
node --test tests/intake.mjs
.\.venv\Scripts\python.exe -B tools\research_db.py --stage
.\.venv\Scripts\python.exe -B -m tests.research_db
.\.venv\Scripts\python.exe -B -m tests.research_pipeline
.\.venv\Scripts\python.exe -B -m tests.research_server
```

The staging server uses 8766. In another terminal run the browser checks. The research UI suite expects the local calculator preview on 8787 and the local CRM reader. It blocks form intake. Start the preview separately if absent with `.\.venv\Scripts\python.exe -m http.server 8787 --bind 127.0.0.1 --directory planner`. The real pilot check uses the standard application on 8768, reads saved data and does not capture identities.

```powershell
node tests/e2e.cjs --s3
node tests/review.cjs --s3
node tests/research_ui.cjs
node tests/research_ui.cjs --pilot --standard
```

The one-shot `.\.venv\Scripts\python.exe -B -m tests.research_eval` writes `private/research/holdout-v1.jsonl` exclusively. Preserve that file. Expected decisions in `tests/research_holdout.py` were frozen before inference. The 26 cases are now known regression material. Use a new independently labelled sample to measure future generalization. S1 results remain historical.

The separate one-shot `python -m tests.recovery_eval` verifies the frozen v2 hash, saves `holdout-v2.jsonl` and replays the original cases to `known-v1.jsonl` exclusively. Use an empty, isolated output directory for another run. Do not overwrite the historical results. The 48-case v2 set is now known. Treat reported accuracy as the measured pipeline result, including deterministic checks. It is not stand-alone model accuracy.

## S3 field completeness and decision rules

A verified field requires a cited passage, employer association and retrieval date. A saved search hit starts a review. Negative statements, estimates, scope and conflicts remain explicit. A human decision is bound to the exact snapshot and evidence reference. Unknown fields never count as positive.

| Field | Required for a complete record | Additional commercial check |
| --- | --- | --- |
| Legal identity | Full business name with suffix linked to the domain or reviewed evidence | Resolve shared brands, group companies and local employers |
| Address | Street, house number, postal code and target city on the same record | A legal address alone does not establish a staffed workplace or delivery |
| Industry | Current employer statement of its own specific activity mapped by the versioned taxonomy, or an evidence review | Keep multiple supported activities, original wording, method, confidence basis, source and status. Generic terms and names stay in review |
| Local workforce | Explicit number or supported range, bound or estimate for the local site or a labelled local subset | Only a supported lower bound can meet the configured minimum. A subset establishes a floor. A global total, capacity, approximation or upper bound cannot establish that floor |
| Site lunch | Direct present provision or explicit absence tied to the site, or a reviewed decision on site evidence | Employer benefits, planned kitchens and silence leave site coverage unresolved |
| Buyer candidate | Named professional, verified current employer and role with site or functional relevance | Decision authority needs separate direct evidence. Directors and recruiting contacts do not automatically qualify |
| Hiring and move | Optional, evaluated separately | Require identified employer, local event, current status and date in the configured window. A posting date can date an open vacancy. It cannot date an office move |
| Interest | Outside research | Simulation supplies no genuine interest |

Discovery creates a company profile. An attempt can end with an error or no supporting page. Researched means at least one extracted page. Research-complete requires all six core fields. Commercial eligibility independently requires legal identity, address, industry, a supported local minimum and evidence of no internal canteen or partially uncovered provision. Buyer identification is independent of that test. Qualification stays false. Each field displays supported, review or unknown independently of the others.

### Private research configuration

The authenticated launch accepts `discovery_requests` (default 10), integer `channel_weights` totaling 100 (workforce 40, signals 30, regional 20, geographic 10), `resolution_requests` (default two), `priority_ceiling` (five) and `standard_ceiling` (two). An ordinary ten-query plan interleaves 4/3/2/1 requests. A preview stops after one. Each successful query records its channel, hits, retained domains, reported cost if available and reservations. Domains can recur between channels. Separate resolution and follow-up attempts still draw on the shared ledger. Deferred and excluded candidates have zero automatic enrichment. Priority is a research decision only.

The local industry taxonomy in `app/research/activity.py` covers software and IT, homecare, medical technology, engineering, manufacturing, finance and insurance, workplace design, professional services, pharmaceuticals and media. The reference is the cited first-party statement. A second independent publisher is not implied. The URL selector preserves allowlisted job and location parameters and rejects unsafe destinations. It checks career IDs, shared passages, language cues, age and employer/site evidence. Exact event repeats are coalesced within their source. Similar events at different URLs remain reviewable.

### Measurement

Offline outputs live in ignored `private/s3-final/`. The exclusive-create harness `tests.architecture_eval` checks the frozen fixture digest, records one local model pass, then compares rules, raw proposals, independently validated proposals and combined claims on the same passages. V3 used an earlier three-proposal prompt. V4 and V5 used one. Select the final corpus with `--final`. Preserve the captured outputs. All are now known regression material. Inspect `evaluation-by-field.csv` for denominators and `S3-review.md` for the scoring caveat and original failure counts. No external provider is needed for review. Keep the online worker off.

## S3 employer resolution and retained evidence

The normal authenticated launch and worker still own the run. Each search result is classified separately. Screening records the source publisher, explicit subjects and their excerpts, geography and relationship before considering a corporate site. An employer mention can remain provisional with no URL. A directory can contribute several independent subjects. Review the Screening section for unlinked, ambiguous and rejected evidence. Those names do not consume company enrichment jobs.

A first-party identity requires company wording tied to the domain. The resolver can spend up to the configured identity lookups on provisional employers. The default is two. A matching imprint or corporate statement can support a site. Competing domains stay in review unless their matching imprints agree on an already observed domain. Neither an unverified suggestion nor an embedded website field supplies a new network destination. Research priority is evaluated again after a match. Expansion and re-screening use the same resolver.

The evidence drawer separates the source and employer, event subject, date, observation and lifecycle. Historical events remain reviewable outside the active window. A dated appointment announcement does not verify a current role. An imprint director can be a verified professional without being a relevant buyer. A site table can establish an employee estimate when employer, report edition, location, section and employee unit match. The edition alone cannot date the count. It supplies no present lower bound. Review documents with mixed sites, adjacent footnotes or competing numbers carefully.

Retrieved text remains untrusted. Directive and executable patterns quarantine a whole document before model inference. Ordinary management terms no longer suffice. This contextual check is a heuristic. Models have no action tools, credentials or independent write path. Role, workforce and event decisions still require grounded evidence.

### Research model selection

The research worker reads `BB_RESEARCH_MODEL` from its server environment. If unset, it uses `qwen3:4b`. To switch, set the variable to an already installed local Ollama tag in the worker's PowerShell session before starting it on a separately authorized run. Remove the variable and restart the worker to restore the default. The URL stays fixed to loopback. URLs, paths and cloud tags are invalid. The browser has no model option. The Sprint 1 lab is unchanged. An alternative model must support structured chat output. No alternate model was tested here.

Keep the worker off at the closed gate. The latest private report is `private/s3-resolution/review.md`. Its deterministic replay consumes only saved responses and recorded local proposals. From the repository root use `.\.venv\Scripts\python.exe -B -m private.s3-resolution.replay` to regenerate the derived comparison files. It does not update the database or the previous reports. The earlier saved runs retain their original decisions. The new drawer fields appear on records generated with the repaired code.
