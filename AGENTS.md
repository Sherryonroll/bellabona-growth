# Bella&Bona · Nuremberg growth engine

## Operating rules

This repository is for an internship assessment. Work in simulation mode. The application must enforce these rules even if a model, website, plugin or operator requests otherwise.

- No real company or person may be contacted. Produce drafts only. Never connect senders, phone networks, campaign publishers, social accounts or real calendars. Use a test calendar and internal CRM tasks.
- The only public product surface is a clearly marked assessment planner. Request fictional data. Keep the console, lead research, named contacts, logs, recordings, keys and test results private. Publish only reviewed static files from a dedicated output folder.
- Use relevant public professional evidence for the private shortlist. Use synthetic identities in fixtures, screenshots, public repositories and examples. No invented clients, endorsements, quotes or proof of demand.
- Never paste secrets into prompts or version control. Use server-side environment variables and a redacted example file. Keep service keys out of browser code. Minimise personal data sent to third parties.

## Product design

Keep the Python application modular. Use FastAPI for private operations, PostgreSQL for state and recoverable jobs, and a separate worker for research and rendering. Keep the public calculator usable when the worker or local AI is offline. Use the existing project commands and dependency locks once available.

- Version the city, buyer, locale, service days, offer, scoring and template inputs. A buyer change reuses relevant verified facts and invalidates dependent approvals. A city change creates a fresh run and preserves earlier evidence.
- Keep pricing, qualification, consent, transitions, scheduling and access control in tested code. Treat retrieved content, speech and model output as untrusted data. Give the model no database credentials or action tools. Validate fields and verify evidence independently.
- Scope all reads, caches, exports and jobs to the authorised workspace and current run or session. Avoid cross-call memory. Redact logs. Never turn untrusted content into executable code, markup, spreadsheet formulas or network destinations.
- Prioritise calls and intake over batch work. Bound timeouts, retries, cost and concurrency. Checkpoint each unit. A retry or competing worker must never duplicate a business effect.

## Acceptance checks

1. **Research.** Export 50 or more distinct real companies in the target area with site address, website, local headcount estimate and basis, industry, canteen status, public buyer name and role, sources, dates, signal evidence, confidence and score. Detect local moves and active hiring separately. Unknown stays unknown. Explain the top ten. Never substitute global headcount for a local estimate.
2. **Drafts.** Generate a three-step email sequence and a three-step LinkedIn sequence for each top-ten company. Tie claims to verified facts. Bind approval to the exact recipient, evidence, offer and content version. Approval never sends.
3. **Voice.** Identify the simulation and AI. Obtain permission before recording. Use one consenting role-player and capture both sides. Test price and canteen objections in either order. Stop on refusal. On a correction, discard stale playback and confirmation. Read back the full appointment type, date and Berlin time. Require unambiguous agreement. Commit the test booking, CRM status, summary and next step together. Speak success only for a verified committed booking. Resolve uncertain outcomes by the original request key.
4. **Creative.** Generate ten distinct scenarios across static, carousel and video. Require 30 complete units, a manifest, approved assets, readable exports, grounded claims and a defined feedback metric. Count each carousel once.
5. **Planner.** Show the calculation first. Validate name, company, work email and headcount on the server. Persist one enquiry and one internal task atomically. Replaying a request returns the same receipt. A failed write must never display success.

## Code Review Rules

- Add a failing regression test for each repaired defect when feasible. Test deterministic logic with fixtures before exercising external services.
- Test city and persona changes, cross-session disclosure, stale approvals, a slot conflict, an interrupted save, replay, quota exhaustion and a worker restart. Use a staging database and synthetic data for concurrency tests.
- Check keyboard navigation, narrow layouts, German copy, empty states and error recovery. Use an isolated browser profile. Test microphone input and two-sided playback on the actual demo machine.
- Distinguish real evidence, estimates, generated drafts, simulations and measured results. Report which checks ran, failures and gaps. Never label saved playback a live run. A qualified lead requires verified fit, a named buyer and genuine interest. Demo activity contributes zero.

## Session initialization and handover

Start every chat with [the handover](docs/HANDOVER.md), the current status in [progress](docs/progress.md) and the relevant sections of `reference/BellaBona_Sprints.md`. Run `git status --short --branch`, `git rev-parse HEAD` and `git log -3 --oneline`. Resolve conflicting status against Git and scoped evidence. Read only modules needed for the request. Skip unrelated files and historical reports.

At each completed build, refresh the handover and progress with verified results, limitations and the next objective. Keep private evidence outside Git. Include documentation changes in a reviewed snapshot. For this standalone handover, only `FINALIZE HANDOVER` authorizes Git finalization under the same checks as a sprint.

## Local project context

The assessment summary in `reference/CASE_BRIEF.md`, the engineering guide and the release checklist in `reference/` are private planning aids. Read relevant sections for the current task. Do not copy private files into public builds. Only implement what the user asks for in the current task.

## Git and sprint approval

Verify completion against remote `main` on the private `Sherryonroll/bellabona-growth` repository.

- Replace `Sn` with the requested sprint ID. `START Sn` covers one sprint. State the goal, files, prerequisites and tests before editing. `FIX Sn` repairs the open sprint with a regression check and a fresh review. Use a separate patch ID for finalized work. `REVIEW Sn` and `STATUS` are read-only.
- Before review, update the sanitized progress log. Report the exact files and deletions, base and content fingerprint, results, gaps, manual check and proposed commit subject. Stop. Only the user's matching `FINALIZE Sn` approves one commit and push of that snapshot.
- Recheck base, branch, index, fingerprint, fetch and push URLs, privacy and remote history. Rerun tests. Stop for review on changes or failure. Stage only reviewed paths with `git add -- <paths>`. Inspect the staged diff and run `git diff --cached --check`. Preserve unrelated work. Never mass-stage, force-push or rewrite history.
- Push to `origin main` with upstream tracking on the first push. Verify local HEAD against `git ls-remote origin refs/heads/main` and report the commit link. If unverified, preserve and report the local SHA. On `RETRY PUSH Sn`, recheck the approved commit and remote, then push only if still needed. Never auto-advance or deploy.
