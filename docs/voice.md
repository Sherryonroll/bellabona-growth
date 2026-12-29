# Voice Studio · private Sprint 6 operator guide

**No further live test is authorized.** Two failed starts and one completed assessment are settled. Leave their receipts intact. The normal application has no Retell call adapter. Loading the Studio reads a local status snapshot and cannot start a call.

## Assessment evidence and limits

One genuine voice conversation with a consenting role-player demonstrated an existing canteen objection. The participant accepted a simulated tasting. The appointment year was unspecified. Booking and CRM writeback belong to Sprint 7. Pricing still needs a live demonstration during the final integrated assessment rehearsal after Sprint 7. That rehearsal requires separate approval.

Median observed response latency was 2.686 seconds. The call cost approximately $0.3533. Both measurements describe one conversation. Retain Emma V2, Willa and Tell-1 as configured. Emma V3 recommendations are deferred.

Review current employee count separately from regular attendance. Check the lunch arrangement, objections, commercial opportunity, tasting and appointment status and missing information against the numbered turns and recording. Human review is required. The deterministic extractor was retained after comparison with two local models. Neither added a validated fact on the known exchange. The repairs used that same exchange, and the separate synthetic set is small. Neither establishes accuracy on unseen calls. See the [integration handover](HANDOVER.md#conversation-evidence-boundary).

## Reopen the last saved assessment without a voice call

In a new PowerShell console under the same Windows account, run these commands from the project root. Use a free loopback port, for example 8769.

```powershell
$env:BB_RESEARCH_STAGE = '0'
$env:GROWTH_PORT = '8769'
.\.venv\Scripts\python.exe -B -m app.voice.live --review
```

Open the freshly created private research launcher for that port. Choose **Voice Studio** and enter the console's one-use code within ten minutes. Keep the code local. The launcher checks consent, workspace and settled receipt, then recomputes the review in memory from the saved final transcript. It cannot place calls, unlock provider credentials or recover missing recordings. Reload in the same session to reopen the review. Stop the review server with Ctrl+C when finished.

**Voice connection** and **Conversation** refer to the reviewed session. A blank session has no verified history. **Playback started** requires actual player progress. It does not certify intelligibility. **Download WAV** creates an unencrypted copy. Use it only with permission and secure the file separately. **Delete local copy** clears the app archive. Separately authorized private evaluation backups and operator downloads have their own retention and deletion lifecycle.

## Before authorization

Use the Windows account that created the encrypted credentials. Run commands in PowerShell from the repository root. Keep the existing private workspace, locked npm dependencies and local PostgreSQL service available. Leave research workers off.

1. Preserve the approved Emma V2 prompt on unpublished agent draft V0. Keep the 238-second duration, one-day deletion, full recording storage, signed links, both memory switches off and the approved safeguards. The app accepts positive provider limits up to 240 seconds and honors the shorter limit on the browser and server.
2. Keep Willa, English (US), Tell-1 and the reviewed safeguards. Verify the opening discloses AI and simulation. Verify the prompt respects refusals and corrections, avoids commitments and uses only fictional information. Leave external tools and webhook destinations empty. Check workspace webhook settings separately.
3. In Billing, verify prepaid trial credit, a current rate compatible with the reserve, no payment method, no automatic recharge, paid QA or paid subscription. Do not proceed if any check is uncertain. Confirm permission for US processing, WebRTC services, two-sided recording and private review. Obtain separate permission before sharing any recording.
4. When the current verification expires or configuration changes, request a fresh read-only check. The explicit command below performs authenticated metadata GETs. It never creates a call.

```powershell
.\.venv\Scripts\python.exe -B -m app.voice.verify
```

Check the returned values against the above list. Verification expires in 24 hours. An unknown value, changed version or unexpected configuration requires review. A new verification replaces the cached report. Credentials stay encrypted with Windows CurrentUser DPAPI. Use `tools/setup_retell.ps1` only for intentional credential setup or replacement. Never paste secrets into chat or command arguments.

For local review without any live permission, use the standard server.

```powershell
$env:BB_RESEARCH_STAGE = '0'
$env:GROWTH_PORT = '8768'
.\.venv\Scripts\python.exe -B -m app
```

Open `private/open-research-8768.html` in an isolated profile, choose **Voice Studio** and use **Reload local status**. Keep the launcher private. Even after all checks pass, stop here until the operator explicitly authorizes one test in chat with `APPROVE S6 LIVE VOICE TEST`.

## One conversation after separate authorization only

Stop the ordinary server on this port with Ctrl+C in its own console. Use headphones and a current Chrome or Edge profile. Verify prompts in the console before entering anything.

```powershell
$env:BB_RESEARCH_STAGE = '0'
$env:GROWTH_PORT = '8768'
.\.venv\Scripts\python.exe -B -m app.voice.live
```

1. Type `CONFIRMED` only after personally checking every condition. Enter the actual prepaid trial balance in whole US cents rounded down (accepted range 100–1000), then the exact authorization phrase. This opens a 15-minute window for one attempt. Reopen the newly generated private research launcher. Select **Voice Studio**.
2. Choose **Office Manager** at fictional Lindenwerk Demo GmbH. Select **Approve scenario**. This approval lasts up to ten minutes. Read and select the three permissions for microphone access, hosted processing and recording. Only the consenting role-player should be present. Choose **Start simulation** once and grant the browser permission only when prompted. The server rechecks the configuration and reserves credit before requesting the temporary join. A failed join can leave an outstanding reservation.
3. Wait for **Connected** and Emma's introduction. End immediately if the simulation or AI disclosure is missing. Use invented details only. Example turns in a natural conversation are “We have 100 employees”, “We already have a canteen, but it closes before our late shift”, “That sounds too expensive” and “Correction, we have 65 employees. Usually 32 people are on site.” Ask about a simulated tasting. Check the proposed appointment type, full date and Berlin time before giving an unambiguous answer. A new completed assessment can proceed to the [S7 review](booking.md) under separate live authorization. Only Growth OS can commit a simulated booking. No real qualification occurs.
4. **Mute** pauses your input. **End** stops the conversation. To withdraw while connected, clear any permission. Do not rely on speech recognition to stop capture. If captions fail, use the controls directly. The timer starts before the browser joins and uses the approved duration. In live mode the client stops if caption monitoring becomes unavailable. Refusal stops qualification. Withdrawal discards local evidence and may leave a cost hold for reconciliation.
5. Check the duration, cost, speaker labels, corrections and tentative extracted facts. Listen to the full introduction, both speakers and the ending. **Check results again** retrieves the same session if processing is delayed. **Load playback** retries the signed multi-channel download. Use **Download WAV** only if permission covers an additional unencrypted local copy. Keep the tab open until review is complete. Stop the authorized server with Ctrl+C.

## Privacy and recovery

The local S6 ledger reserves the approved duration and $1.00 together. Each workspace can spend up to $6 and use up to 26 minutes. If there is less time left than the full configured duration, the next start is blocked. A pending session blocks another attempt across restarts. On settlement the actual duration and provider cost, rounded upward to cents, replace both holds. Never retry a failed start. Never assume a provider wallet balance from these figures.

The $1.00 planning reserve uses four minutes at twice the $0.11/min baseline ($0.055 infrastructure, $0.035 Tell-1, $0.015 platform voice and $0.005 safeguards), plus 12 cents for analysis and rounding. Doubling the entire baseline models up to 8,000 context tokens against a 4,000-token scaling threshold. This allowance is not a hard provider limit. Check current rates, add-ons and prepaid-only restrictions before each authorized test. [Published pricing](https://www.retellai.com/pricing) and [context adjustment](https://docs.retellai.com/accounts/billing-exceptions).

The server marks each source as synthetic or live. The audio control always identifies saved playback separately. Review the numbered prospect turns and subsequent agent replies. An explicit simulated acceptance is only a transcript observation. The S6 outcome cannot commit a booking. The separate S7 workflow checks new assessment evidence and requires human approval. Historical playback is read-only. Possible commercial value and missing information remain separate from reported facts.

If the start response was lost, do not repeat it. For an outstanding reservation, close the server, verify the existing call in Retell History and obtain authorization to retrieve that result. Run `.\.venv\Scripts\python.exe -B -m app.voice.live --recover` with the same operator settings. Enter an existing call ID at the masked prompt or press Enter to search by the exact original receipt. Then enter `RECOVER`. The app requires one unambiguous match and rechecks the ID, receipt, web call type, agent and numeric version against the detailed result. For `error_user_not_joined` it accepts only a terminal error with matching positive start and end timestamps, explicit zero duration, zero billed seconds, zero cost, no cost items and no conversation evidence. This clears only that hold and skips media retrieval. Enter `KEEP` only with continuing consent. Otherwise press Enter for cost-only recovery. Revoked consent prevents restoring the local recording. Leave any ambiguous, mismatched or unpriced result on hold.

Local notes and retrieved audio are DPAPI-encrypted under ignored `private/retell`. **Delete local copy** removes the session's local notes and audio. Financial receipts and a minimal revocation marker remain. Remove downloads separately. Local deletion does not change Retell storage. Verify provider-side deletion separately. No automatic provider deletion request is made by this app.

The browser receives temporary join details only. The server retrieves the signed stereo WAV from the reviewed storage host. An unfamiliar host, invalid channel count or incomplete file blocks playback. One completed role-play established that the gateway, two-sided WAV and playback worked on this machine. The original live captions were transient. Never fill gaps by appending captions to the final transcript. References follow the numbered final turns even when speech overlaps. Review ambiguous recognition against the audio. The cost and attendance of one simulation do not establish demand. The local English extractor reports candidate facts for human review. Zero custom Retell extraction fields were reported.

## Diagnosing a failed start

Stop after a failed start. Save only the displayed stage and HTTP status if present. Never share headers, network exports, raw responses or signed links. The operator console and an encrypted private diagnostic retain only a bounded server error code for creation or attachment failures. If a valid provider ID arrived, it is saved even when validation blocked the browser join. An absent ID alone does not establish that creation failed.

The server supplies a temporary gateway token to the pinned 3.0.5 client. It validates expiry and the returned ICE endpoints, including exact Google and [Cloudflare STUN](https://developers.cloudflare.com/realtime/turn/) addresses. Do not broaden the allowlist if another address appears. The locally served module suppresses the raw startup error body and stops late media after cancellation. Recheck both adaptations before an SDK change. The browser gateway uses HTTPS under the restricted WebRTC proxy path. The private server verifies that the same receipt is ongoing before opening the separate [monitor WebSocket](https://docs.retellai.com/api-references/monitor-call-websocket) for captions. Gateway acceptance can precede remote audio readiness. Wait for Connected and the spoken disclosure. No account key goes to the browser.

The [creation response](https://docs.retellai.com/api-references/create-web-call) supplies an absolute Unix expiry in milliseconds. Its lifetime can exceed the 15-minute operator authorization window and the 238-second conversation limit. The server requires an integer in epoch milliseconds and checks it on receipt and at handoff. The browser subtracts elapsed request and startup time from the server's remaining lifetime. No expired credential is renewed or substituted. Missing fields, malformed values, wrong units, server expiry and browser expiry have separate messages. Call history may omit this creation-only field.

## Offline verification

```powershell
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .\tests\retell_setup.ps1
pwsh.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .\tests\retell_setup.ps1
.\.venv\Scripts\python.exe -B -m pytest -q
node --test tests/intake.mjs
node --check app/static/js/voice.js
.\.venv\Scripts\python.exe -B -m tests.voice_db
.\.venv\Scripts\python.exe -B -m tests.voice_browser
.\.venv\Scripts\python.exe -B -m tests.voice_controls
.\.venv\Scripts\python.exe -B -m tests.voice_fixture
```

The staging suite uses the separate loopback `bb_s6_stage` database, mocked Retell traffic and a decoder double. Extended controls also use the actual WAV decoder on zero-filled stereo PCM. The browser suite blocks outbound requests and microphone access. The installed client runs against synthetic media, peer and gateway objects for a complete simulated join, relay and STUN handling, mute, audio playback requests, disconnection, permission denial, gateway rejection, clock offsets, delayed startup and late withdrawal. A separate synthetic client exercises the full review flow. These checks do not verify live audio.

For a new local database or an upgrade, run `.\.venv\Scripts\python.exe -B -m tools.voice_db --stage` for the stage and `.\.venv\Scripts\python.exe -B -m tools.voice_db` for the operator. Existing receipts without measured time are charged the full four minutes conservatively. No migration is needed on the already upgraded demo machine.

The frozen synthetic set is in `tests/voice_holdout.json`. Replay the stored first-run local model answers with `.\.venv\Scripts\python.exe -B -m tools.voice_eval`. This requires the private evaluation evidence. No model is required for the Studio. The separate collection option uses local inference and requires explicit authorization.

See Retell's [agent settings](https://docs.retellai.com/api-references/get-agent), [version management](https://docs.retellai.com/agent/version), [web calls](https://docs.retellai.com/api-references/create-web-call), [call results](https://docs.retellai.com/api-references/get-call), [webhooks](https://docs.retellai.com/features/register-webhook) and [billing guide](https://docs.retellai.com/accounts/billing).
