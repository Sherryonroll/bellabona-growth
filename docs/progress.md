# Sprint progress

Use Git history and the private remote SHA to confirm finalization. Each entry describes the snapshot at review time.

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
