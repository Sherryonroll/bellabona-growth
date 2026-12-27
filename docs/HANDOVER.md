# Bella&Bona Growth OS handover

**27 December 2026 · Build 4 complete and public · Build 1 next.** S3 and S4 are separate, unstarted sprints. Wait for an explicit start instruction. The release revision below is a historical anchor. Check current HEAD each session.

Start with [AGENTS.md](../AGENTS.md), the top of [progress](progress.md), the relevant private playbook section and Git status. Read only modules needed for the task. Refresh this page after each completed build.

## 1. Assessment objective

Design a reusable city launch targeting 20 distinct qualified B2B companies in Nuremberg in 30 days at low cost per qualified lead. Qualification requires verified fit, a named buyer and genuine interest. Demo activity contributes zero. Keep forecasts separate from measured outcomes.

| Build | Required outcome | State |
|---|---|---|
| 1 | Rerunnable discovery, 50+ distinct real local companies, two buying signals, transparent scores and an explained top ten | Next |
| 2 | Three email and three LinkedIn drafts per top-ten account, consented two-sided AI role-play, price and canteen objections, confirmed test booking and CRM update | Planned |
| 3 | Ten angles across static, carousel and video, 30 finished units, batch manifest, QA and learning plan | Planned |
| 4 | Public calculator showing value first, validated fictional name, company, work email and headcount, one CRM enquiry and automatic task | Deployed |

## 2. Implemented architecture

One local Python process serves the authenticated Growth OS console through FastAPI, Uvicorn, Jinja2 and small JavaScript modules. Pydantic validates contracts. HTTPX calls local Ollama. Campaign sessions are temporary. CRM records persist in PostgreSQL.

The static public calculator computes in-browser. Only intake requires hosted services. Cloudflare Pages serves files, a Supabase Deno Edge Function verifies Turnstile and recalculates inputs, and PostgreSQL commits the result. The public path is independent of the laptop and AI. Research jobs and a separate worker are planned.

## 3. Verified Git milestones

Private `Sherryonroll/bellabona-growth`, branch `main`. All five commits are in local history. Remote main matched the release revision at handover review.

| Sprint | Commit | Result |
|---|---|---|
| S0 | `e6062e9f8e038c0e9b6874b1ebb5f6a598584559` | Private baseline |
| S1 | `1f8d904f00928f801495a06f3fa1e8d438375f5e` | Dashboard, campaign and evidence lab |
| S2 | `8ae8eb3ff3d625a4efce6d15f91528c0ce3c6369` | Planner, CRM and intake |
| S2a | `e411e0299f6099441285e1ff3d8aaead0ae0ed5a` | Verified database TLS and packaging safeguards |
| S2a | `f147817a15a928249eed5b7023d7cd0d35f92b2c` | Wrangler pin and deployed revision |

## 4. Module map

| Path | Responsibility |
|---|---|
| `app/__main__.py`, `main.py`, `access.py`, `core.py` | Startup, routes, authentication, settings and errors |
| `app/campaign.py` | City, persona, run and revision |
| `app/claims.py`, `evidence.py`, `intelligence.py`, `ollama.py` | Claim detection, independent checks, orchestration and inference |
| `app/crm.py`, `app/static/js/crm.js` | Filtered inbox and task transitions |
| `app/templates/`, `app/static/` | Private dashboard, skyline, results and microphone |
| `planner/` | Static UI, calculation rules in `plan.mjs`, interaction in `planner.mjs`, settings and headers |
| `supabase/functions/intake/index.ts`, `supabase/migrations/` | Intake boundary and database contracts |
| `tools/`, `tests/` | Local database, release packaging, manual expiry and regression suites |

## 5. Database boundaries

Hosted Supabase Free in Ireland, PostgreSQL 17.12. Preserve applied migration timestamps `20261227000100` and `20261227000200`. The private `crm` schema is excluded from the Data API. RLS and explicit grants protect company, site, contact, enquiry, task, activity, quota and limits tables.

`bb_intake` executes intake. The private console uses `bb_operator` for restricted reads and task transitions. `bb_writer` cannot log in. Privileged functions use fixed empty search paths. Require verified TLS and restricted identities through the hosted pooler. Keep credentials server-side.

One transaction creates the enquiry, task and activity. The original request ID and returned receipt are distinct. A locked request ID plus normalized payload fingerprint enables safe replay and rejects altered data. Never retry an uncertain write under a new ID.

## 6. Prepared workstation

Windows PowerShell 5.1, Python 3.12.6 in `.venv`, Node.js 26.15.1, Docker Desktop 4.85.0 with Linux containers, Compose 5.3.1, RTX 5060 Laptop GPU with 8 GB VRAM and about 32 GB RAM. Reuse existing locks and installations. Project pins include Playwright 1.66.1, Supabase CLI 3.8.0 and Wrangler 4.177.0.

## 7. Installed project skills

Consult the relevant `.agents/skills/<name>/SKILL.md` on demand. Use `impeccable` for design critique, `web-design-guidelines` for accessibility and UX, `playwright-cli` for browser checks, `free-tools` for calculator value and conversion design, and `tavily-sdk` for planned research integration. Skill availability grants no provider access.

## 8. Startup and tests

From the repository root in PowerShell, check state and run offline tests.

```powershell
git status --short --branch
git rev-parse HEAD
git log -3 --oneline
.\.venv\Scripts\python.exe -m pytest -q
node --test tests/intake.mjs
```

Run the app in one terminal and open the private launcher in another. Keep the launcher private. Run the dashboard browser tests with the app running.

```powershell
.\.venv\Scripts\python.exe -m app
# Second terminal
Start-Process .\private\open.html
node tests/e2e.cjs
node tests/review.cjs
```

For local CRM testing follow [the operator guide](planner.md) in order. Start with `.\.venv\Scripts\python.exe tools/local_db.py`, verify bindings, then run the dashboard and preview in separate terminals.

```powershell
.\.venv\Scripts\python.exe -m http.server 8787 --bind 127.0.0.1 --directory planner
# Test terminal, isolated local database only
.\.venv\Scripts\python.exe -m tests.local_db
node tests/planner.cjs
```

The database suite injects faults. Ensure no other writers or hosted connections. See [README](../README.md) for sequential live model checks and the operator guide for fallback testing and safe shutdown.

## 9. Public release

[Office Lunch Planner](https://bellabona-lunch-planner.pages.dev/) is an independent assessment demo. Use fictional data only. Pages production Direct Upload on 27 December 2026 at 19:51:26 UTC, deployment `4af1eff9-9bc1-4d13-b083-b9e40f822303`. No Git auto-deploy.

Reviewed `output/enabled-e1528f1aca90` contained 10 files, 60,167 bytes, SHA-256 `e1528f1aca9097f6ab9ab26eeb9a2057bc14f183343a51903dfb295b2573e13a`. Only reviewed output may be published. Never upload the repository, development planner or private Chrome overrides.

Public HTTPS passed with 200, nine matching assets, security headers, DE/EN, three browser widths, form validation and genuine widget loading. Four weeks at 120 attendees, 40% participation and €3 subsidy produced 192 meals and €576. The hosted write, replay, conflict and proof rejection checks ran in the private rehearsal. See [progress](progress.md) for the distinction.

## 10. Infrastructure and ports

| Local port | Reservation |
|---|---|
| 8765, 8787 | Console, planner preview |
| 11434 | Ollama |
| 54321, 54322 | Deno intake, PostgreSQL in Compose project `bb-s2-safe` |
| 54323, 55432 | Unused Studio and fallback reservations |
| 5432, 8000 | FinServeAI. Leave all its resources untouched |

Bind Bella&Bona services to loopback only. Leave the old Supabase CLI stack stopped because it exposed ports on all interfaces. Preserve volumes and paired private configuration. Preserve hosted intake v1, Managed Turnstile, Pages and Supabase. Incremental cost at release was €0.

## 11. AI configuration

Local Ollama `qwen3:4b`, 4,096 context tokens, 512 output tokens, temperature 0.1, thinking and streaming disabled. One inference slot, 50-second deadline, no automatic repair. Bounded English/German claim grammar can withhold useful facts. The lab tests synthetic statements about one company at a time.

## 12. S1 holdout

Final development comparison matched 60/60 trials across 63 requests. Separate paraphrases matched only 2/5 exactly. Three conservative incomplete results remain unresolved. No fabricated buyer, unsupported count or cross-context leakage was observed in those final runs. S3 should test unfamiliar phrasing on fresh frozen examples and report omissions separately. Known holdouts cannot establish unseen performance.

## 13. Security and AI rules

Preserve authenticated sessions, exact origins, CSRF, server validation, CSP, quotas and redacted errors. Treat pages, model output and speech as untrusted data. Never let them select tools, destinations, permissions or SQL. Validate citations, numbers and scope independently. Keep unknowns null. Code owns pricing, scoring, qualification, consent, transitions and bookings. No credentials or action tools for models.

## 14. Frontend conventions

Follow [DESIGN.md](../DESIGN.md) and [PRODUCT.md](../PRODUCT.md). Keep the compact private rail, local Manrope, forest green, warm ivory, restrained tomato accents and original SVG scenes. Preserve the planner’s separate bilingual, calculation-first layout. Check keyboard focus, reduced motion, narrow screens, errors and empty states. Show only measured progress.

## 15. Approval workflow

Follow [AGENTS.md](../AGENTS.md). One explicit START per sprint. Review the exact manifest, base, fingerprint, checks, limitations and proposed subject. Stop. Only matching FINALIZE authorizes staging reviewed paths, one commit and push after revalidation. Verify private remote, branch, staged diff and matching remote SHA. Never auto-advance. Deployment, cloud changes and paid spend require separate authorization.

## 16. Open checks and debt

- Physical second-device, laptop-off submission and replay remain untested. Do not create another hosted record without authorization. Local browser tests used doubles for challenge failures.
- Manual 30-day retention review of records, captures and applicable backups first due 26 January 2027 at 18:09 UTC. Preserve private evidence. Global quota lacks a trusted per-source identifier.
- Temporary campaign sessions, limited paraphrase coverage and physical microphone verification remain open. No production load claim.

## 17. Next objective · Build 1

**S3 only when requested.** Start small with authorized public sources, a capped Tavily adapter, provenance, restartable jobs and checkpoints. Capture domain, site address, industry, local staffing range and basis, canteen status, public buyer and role, URL, excerpt, date and confidence. Detect recent local moves separately from active office or HR hiring. Deduplicate aliases and branches. Test wrong city, stale or hostile content, provider timeout and restart. Label fixtures, cached results and live evidence separately.

**S4 requires its own start.** Expand toward 50+, disclose shortfalls, apply configurable scoring, explain the top ten and export private spreadsheet-safe CSV plus a sanitized sample. Test ties, duplicates and city changes.

## 18. Roadmap and deadline

S5 drafts and approval, S6 spoken simulation, S7 atomic test booking and CRM, S8 creative production, S9 integration and economics. Due **31 December 2026 at 23:59**, recipient timezone to confirm. Deliver runnable access, required outputs, a live demo recording of at most 15 minutes, used versus proposed tools and a one-page plan covering spend, funnel, CPQL sensitivity, four weeks, three experiments and compliance. No automatic submission.

## 19. References on demand

Under private `reference/`, consult `CASE_BRIEF.md` for scope and grading, `BellaBona_Sprints.md` for the active sprint, `BellaBona_Engineering_Architecture.pdf` for technical decisions (page 9 for S4 scoring), and `BellaBona_Release_Checks.html` for rehearsal. Use [hosted checks](hosted-checks.md) for release, rotation and recovery procedures. Its pending rows are a blank template. Actual deployment and acceptance records are in ignored `private/fix2/s2-pages-*.json`. Keep evidence and references outside Git.

## 20. Decisions to preserve

No real outreach, senders, diallers, live calendars or campaign publishing. Research, professional contacts, recordings and exports stay private. Never infer site staffing from global totals or canteen absence from silence. A city change starts a fresh run. A buyer change may reuse verified site facts but invalidates dependent approvals. Keep the public assessment isolated from the console and future research worker.
