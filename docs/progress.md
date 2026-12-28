# Sprint progress

**Current status · 28 December 2026** — S0 through S2a finalized. Build 4 is complete and [publicly deployed](https://bellabona-lunch-planner.pages.dev/). Build 1 S3 awaits review. S4 has not started. See [handover](HANDOVER.md) for the restart checklist.

Use Git history and the private remote SHA to confirm finalization. Earlier entries preserve review-time findings. The release record below supersedes pending S2 and S2a statuses.

## S0 · Setup and recovery point

- **Changes** — Documented local checks and sprint approvals. Expanded Git exclusions for private data, credentials, media, model files and machine-specific tools. Preserved the existing npm metadata and skill source pins.
- **Checks** — Verified Git identity, Windows PowerShell 5.1, Python 3.12.6, Node.js 26.15.1, npm 11.21.3, Playwright 1.66.1 and five local skills. An isolated offline Chromium page passed. Host checks confirmed local Qwen3 4B availability and Chromium after sandbox access failed. Git ignored all 96 private sample paths and allowed all 13 control paths.
- **Limits** — No application or inference test. GitHub CLI unavailable at initial inspection. The connected account matched, but a repository lookup returned 404.
- **Next dependency** — Verify the empty private GitHub target and origin before finalization. Wait for explicit sprint approval and a separate start instruction for any further work.

**S0 finalized** — After the review above, the private repository and empty origin were verified. The first push established upstream tracking. Local HEAD and remote main matched `e6062e9f8e038c0e9b6874b1ebb5f6a598584559`.

## S1 · Local dashboard and intelligence lab

- **Changes** — Added an authenticated loopback console, temporary campaign revisions, a zero-state pipeline, five synthetic scenarios, bounded Ollama classification with independent evidence checks, service diagnostics and local microphone playback. Added dependency pins and setup instructions.
- **Checks** — 40 deterministic backend tests passed. Playwright exercised keyboard interaction, eight viewport widths, campaign changes, cancellation, error recovery, safe rendering and synthetic media. The initial local model evaluation rejected seven unsupported results. The final constrained schema passed all 15 trials. Private captures and measured data stay outside Git.
- **Limits** — Narrow English fixture grammar, one process, one inference slot and temporary sessions. The small model sample cannot establish production reliability. Physical microphone playback still needs operator confirmation.
- **Next dependency** — Await S1 review and explicit finalization. Verify the approved snapshot against private remote history before any later sprint.

## FIX S1 · Dashboard, city artwork and evidence review

- **Changes** — Refined the campaign, pipeline preview, evidence citations, local health and opt-in audio. Added eight local landmark scenes and a seeded fallback. Added bounded bilingual claim checks and tied results to the campaign run, revision, buyer and submission. No new dependencies in this iteration.
- **Checks** — 86 deterministic tests passed. Chromium passed the original suite and the extended review across nine requested sizes, including distinct sessions, delayed responses, keyboard flow, simulated outages, safe rendering and synthetic media. The initial resize check exposed a rail transition issue. The corrected build passed the overlap checks. An offline 80-draw run returned to its original DOM size. The original 15 live smoke tests passed.
- **Evidence** — The initial expanded comparison matched 21 of 60 scenario trials. Interim builds rejected several structured responses. The final development run matched 60 of 60 trials over 63 Qwen requests. Five separate paraphrases produced two exact matches and three conservative incomplete results. No invented buyer, unsupported count or cross-context leakage was observed in the final runs. Detailed metrics and screenshots remain private.
- **Limits** — The grammar can miss useful facts in unfamiliar wording. Sessions are temporary, analysis is single-slot and physical microphone verification is pending. No commercial activity or production deployment.
- **Status** — S1 remains open for review. Wait for explicit approval of the replacement snapshot. S2 has not started.

**S1 finalized** — The approved FIX S1 snapshot was committed and pushed. Local and private remote main matched `1f8d904f00928f801495a06f3fa1e8d438375f5e`. The previous holdout limits remain for S3.

## S2 · Office Lunch Planner and private CRM

- **Changes** — Standalone German and English planner, local Supabase PostgreSQL 17 migrations, validated Edge intake, automatic internal review task and authenticated CRM. Assessment data only. See [operator guide](planner.md).
- **Verification** — 88 pytest checks, three Node suites, S1 Playwright regressions including seven local browser analyses and 15 standalone smoke trials passed. Both S2 pages passed nine viewport checks. The browser test recovered a committed response after a reload and verified task changes. The receipt and history survived a local stack restart. Calculation and console remained usable during a real storage outage.
- **Database** — Twenty concurrent copies yielded one creation and 19 replays. Conflict handling, distinct graphs, 52 denial checks across five roles, shared quota and a forced task failure followed by recovery passed. Dry-run expiration left a recent record intact.
- **Corrections** — Fixed local Docker hostname resolution, JSON binding, dashboard anchor handling and role-test setup. The mobile summary and proportional attendance defaults address design review findings.
- **Limits** — The CLI publishes development ports on all interfaces. Stack stopped after verification. Local gateway wildcard CORS needs hosted verification. Turnstile tested with a double. No hosted writes, live deployment, production load claims or automatic cleanup. Public and independent-device acceptance pending separate approvals.
- **Status** — S2 open for review. No staging, commit, push or next sprint.

## FIX S2 · Local isolation and deployment preparation

- **Preservation** — S1 base unchanged. The prior CLI stack and volumes remain stopped and separate. The two unhosted SQL files form a fresh baseline for a new Compose project.
- **Changes** — PostgreSQL 17 and a Deno intake service use explicit loopback publishing. Added strict runtime connection settings, atomic quotas, database validation, approval-gated packaging, calculator-only output, verification recovery and manual retention review. The dashboard rail now includes a filtered commercial inbox and task timeline. Refined German and English planner copy, weekday indicators and mobile estimate. Added a local illustrative participation comparison.
- **Verification** — Docker and Windows reported only loopback bindings. Passed 90 pytest checks, five Node tests, 57 permission denial probes, 20 concurrent requests with one creation, saturated replay, quota and expiry rollback. The database outage check and subsequent recovery passed. Both S1 browser suites passed with seven live analyses. S2 Playwright covered nine layouts on both pages, filtered transitions and a lost response. The initial calculator-only artifact referenced a removed form node. Corrected and retested the packaged calculator. Simulated widget failures and fresh proof retries passed.
- **Pending** — Independent-device isolation, hosted migrations, TLS and pooler connections, CORS, live Turnstile, production logs, publishing and acceptance. Global quota is active without a trusted per-source identifier. The submission build is blocked pending evidence. No changes to the S3 holdout work.
- **Status** — Replacement S2 snapshot awaiting explicit review. No hosted changes, deployment or Git finalization.

**S2 finalized** — Local and remote main matched `8ae8eb3ff3d625a4efce6d15f91528c0ce3c6369`. Subsequent authorized setup applied both hosted migrations with original timestamps, verified restricted CRM connectivity and reserved an empty Direct Upload project and Managed widget. The pre-existing Wrangler 4.177.0 dependency changes remain separate.

## S2a · Intake database TLS

- **Changes** — Bundled the verified public Supabase root with the Edge entry point, pinned the PEM for Postgres.js only and restricted hosted configuration to the approved pooler and Pages origin. Updated the JSON parameter types, packaging checks and [rotation procedure](hosted-checks.md).
- **Evidence** — The initial regression lacked a CA. Packaging accepted another Pages origin and a missing module. Deno also rejected two generic object types. Corrected and retested. Deno 2.5.6 type checking and local bundle inspection passed. Fresh processes rejected the unknown issuer and wrong hostname, timed out against a stalled peer in about four seconds and completed an authenticated read-only intake identity query with the embedded CA.
- **Regression** — 91 Python and 7 Node tests passed. Local Compose passed 57 denial probes, concurrency, replay, quota and rollback checks. Both browser suites for S2 passed, including nine sizes on both pages and simulated widget recovery. The fallback digest was unchanged. Publishing remains blocked without approval.
- **Status** — Awaiting S2a review. The hosted Edge runtime, gateway, live challenge and public browser path remain unverified. No hosted writes, deployment or publication during S2a.

## S2a finalization and Build 4 release · 27 December 2026

- **Git** — TLS patch `e411e0299f6099441285e1ff3d8aaead0ae0ed5a` followed by Wrangler pin `f147817a15a928249eed5b7023d7cd0d35f92b2c`. Local and remote main matched the latter at handover review.
- **Hosted rehearsal** — Verified restricted database access and TLS, gateway and origin behavior, and genuine Turnstile. One fictional submission returned 201 with one enquiry, task and activity. Fresh proofs gave the original receipt on replay (200) and conflict on changed data (409). Expired and reused proofs returned 403. Counts stayed unchanged during replay checks.
- **Public release** — Direct Upload to Pages production at 19:51:26 UTC, deployment `4af1eff9-9bc1-4d13-b083-b9e40f822303`. Approved artifact SHA-256 `e1528f1aca9097f6ab9ab26eeb9a2057bc14f183343a51903dfb295b2573e13a`. Public HTTPS returned 200, resolving the earlier 522. Nine assets and headers matched. Clean browser checks covered DE/EN, three widths, calculations, exclusions and form validation. No pre-widget console errors. Normal Chrome loaded genuine Turnstile. No additional public enquiry was submitted.
- **Limits** — Physical second-device and laptop-off submission and replay remain untested. Manual retention review first due 26 January 2027 at 18:09 UTC. Demo activity contributes zero qualified companies. Preserve the private release evidence and the S1 holdout findings.

## S3 · Lead Intelligence · awaiting review

- **Base** — `59a5d6917204b47fc7837e220185232f121c8966`. Local dedicated PostgreSQL databases, restricted roles, leased jobs, scoped evidence, field decisions, AI checks, usage ledger and private dashboard. See [operations and limits](research.md).
- **Pilot** — 12 screened employer candidates processed, six supported city addresses, one local team lower bound, no verified purchasing authority or complete records. No confirmed fresh signal or site lunch coverage. A second city returned ten raw hits and no accepted candidate in its one-query preview. The Nuremberg snapshot checksum was unchanged.
- **Cost** — Across both cities 107 reserved, 91 reported, including the initial 30 reserved and 20 reported. Eight unresolved calls and one rate limit remain reserved. Usage endpoint counters did not reconcile. No billing changes.
- **Evaluation** — Frozen 26-field sample, 18/18 valid model responses. Four accepted positives from ten expected, all four supported. 22 abstentions and 20/26 exact target decisions. Workforce recall 0/3. S1 results remain unchanged. Preserve ignored evaluation files.
- **Checks** — 118 pytest and seven Node intake checks passed. Staging covered claim races, cancellation, competing final reservations, replay, restart, quota, 429 and timeout. Both original dashboard suites and research Chromium checks passed after fixing mobile overflow and stale reads. CRM read and calculator smoke only. An accidental Node invocation of the Deno integration probe failed before connecting. No hosted retest, public changes, outreach or S4 work.
- **Next** — Await explicit review. Improve local attribution and extraction coverage before scaling. No staged files, commit or push.

## FIX S3 · Replacement review pending

- Base `59a5d6917204b47fc7837e220185232f121c8966` matches the private remote main. The previous working snapshot `a1cc82399da14be2c0f79a71ebf88f855673eeb9b1eeb13ac6321f4e73841699` and database backup are retained privately. All 51 parent documents matched after recovery.
- Local changes cover source screening and origin, field queries, scope-aware passages, numerical bounds, independent evidence checks, public roles, employer and site benefits, dated events and missing-field explanations. Additive local screening migration. Normal app on 8768 verified in two isolated browser sessions.
- All twelve reprocessed. Seven supported local addresses by automated review, nine including independent checks. Six verified professional identities, one relevant candidate, no purchasing authority. One employer and matching site canteen confirmed independently. One subset supports 30 staff. No supported 50-person minimum, complete records, genuine interest or verified fresh events.
- New 48-case frozen set measured 24/26 recall, 15/15 workforce, 24/24 target precision, 22/22 correct abstentions and 2/4 event recall. Only three of the 24 accepted targets had model agreement. Known 26-case replay reached 8/10. Both datasets are now known. No S1 holdout changes.
- Recovery spent 22 reported credits on 27 reservations. Cumulative 113 reported and 134 reserved. The 135 gate remains. Usage counters lag and the conservative balance is an estimate. See [operations](research.md).
- 147 Python and seven Node tests passed. Staging database, restart, quota, cancellation, duplicate prevention, mocked pipeline, recovery, dashboard, isolation, CRM read, calculator and keyboard/layout checks passed. No hosted changes, real outreach, S4 implementation, staging of files, commit or push. Review the replacement manifest before any finalization.

## FIX S3 · Final offline architecture review pending

- Base `59a5d6917204b47fc7837e220185232f121c8966` on main. Prior 45-file review `65008fff4fa104d241de99e2b81b960fad931d2be4157d6964becc28b93ca741` verified and archived privately with a local database backup.
- Added explicit activity classification, separate completeness and eligibility states, four configurable discovery channels, research triage, company ceilings, source screening, employer and event resolution, department evidence and independent local proposals. Dashboard changes show status, review clues and AI contribution.
- Offline reconstruction only. Two of twelve have supported industries. Nine have cited addresses. Six have verified professionals, one relevant buyer. One local subset of 30, no proven minimum of 50. Group meal provision needs entity confirmation. Seven of the original twelve warrant enrichment. A historical selection simulation retained eleven of twelve cited pages, with zero previously labelled off-task among 35 chosen.
- First-pass combined exact claims on three separate frozen sets were 16/19, 14/16 and 8/9 with one unsupported acceptance each. No validated incremental AI claim or AI veto loss. Fixed two variants of planned meals and a combined-city workforce error. Known targets match 74/74 earlier and 71/72 newer under strict date scoring.
- 178 Python and seven Node checks passed. Staging database, isolation, restart, quota, mock provider, CRM read, calculator preview, private pilot read and synthetic desktop/mobile browser suites checked. Ledger remains 113 reported, 134 reserved at gate 135. No external research, hosted changes, deployment, outreach, commit, push or S4 work. Await user review. Exact manifest and results are in ignored `private/s3-final/`.

## FIX S3 · Employer resolution review pending

- Verified the 55-file approved snapshot `1dc2776d69b1dc90f1465a968e1f8cc1ef54d0f0c07468a368f0bcd6eec7abef` on main at `59a5d6917204b47fc7837e220185232f121c8966`. Archived it and the preceding validation privately.
- Live validation before this fix consumed 12 reservations and reported 10 credits. None of its four initial automatic selections was a defensible employer. Four operator-selected records were saved. The gate is closed at 146 reserved, 123 reported. No provider traffic or gate change during this offline repair.
- Source classification and employer attribution now precede enrichment. Verified domain evidence, provisional names, report estimates, historical event timing and leadership are distinct. Research model selection is server-side. No Sprint 1 changes.
- On the same 33 hits, exact normalized names matched 11 of 13 reference employers among 14 proposals. All four focal names recovered. No previous publisher selected. Exact cached responses for zero, two and four identity lookup slots resolved one, three and four domains. One query had no saved response. No new minimum, current buyer, authority, interest or AI-only fact. One report estimate, one executive identity and a historical branch lead became visible.
- 232 Python and seven Node tests passed. Staged PostgreSQL with synthetic data, worker mocks, authenticated history, browser isolation and dashboard checks exercised. Preserve all 82 historical snapshots. No staging of Git files, commit, push, deployment or Sprint 4 work. Await user review.
