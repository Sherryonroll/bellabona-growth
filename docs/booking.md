# Sprint 7 · Simulated booking and commercial CRM

All people, outcomes and appointments in the rehearsal are fictional. Nothing sends, calls, invites or qualifies a real lead. The scripted exchange is a synthetic fixture. It does not run Emma. The historical voice assessment is separate and remains read-only.

## Saved review amendments · S7.2

The existing saved decision stays in force until a separate amendment is approved. A practice case belongs to its original browser session. For an offline demonstration choose **Tasting · Review a transcription error**, select a free test time and save without booking. Open the same record in **CRM & Enquiries → Voice simulations**. Choose **Review and amend**. Use the script in place of audio only for the explicitly labelled synthetic example.

### Recorded assessments

Only after separate operational authorization, confirm the local operator and paired database are present. The following commands add the amendment table to the existing local database and start the offline amendment launcher. They must not be used to replace a missing workspace. For isolated tests use `tools.booking_db --stage` instead.

```powershell
$env:GROWTH_PORT = '8770'
.\.venv\Scripts\python.exe -B -m tools.booking_db
.\.venv\Scripts\python.exe -B -m app.voice.live --amend
```

1. Select the matching local recording by number. Open `private/open-research-8770.html` in an isolated browser. In Voice Studio enter the one-use console code within ten minutes and choose **Open saved conversation**. Keep the code private. No live adapter is enabled. The ordinary `--review` launcher cannot authorize amendments.
2. In the same browser session open **CRM & Enquiries → Voice simulations**. Match the original reviewed conversation. Choose **Review and amend**. A new ten-minute window starts. Load the private recording, inspect the original extraction, previous decisions, buyer corrections and complete transcript. Use each timestamp to play the relevant segment. Compare both voices, especially the request, full readback and complete answer.
3. Accept only interpretations supported by audio. No free-text edit supplies a year, date, time or agreement. Confirm the full revised commercial view, including estimates and any values reverting to unknown. Corrections can only use the listed evidence. If a necessary interpretation is unavailable, stop and retain the saved decision.
4. Choose **Check revised outcome**. If separately authorized to recover a booking, verify one future, free half-hour cell, a complete matching weekday, date, four-digit year, Berlin time, appointment type and clear uninterrupted agreement. Select **Include this simulated booking** and check the revised outcome again. A refusal, conditional answer, alternative, missing evidence, slot conflict or expiry must never be overridden.
5. Explain the reason without identifying details. Attest to listening. Check the fresh approval box only after reviewing the exact preview. **Approve revision** commits the amendment and any booking together. Verify the same case, revision history, booking reference when applicable, CRM status and internal next action. No invitations are sent. After a lost response check the existing receipt and record before any further action. Never recreate the conversation to retry.

The original encrypted decision and original task remain historical. CRM details and search project the newest approved revision as the current outcome and action. The case and slot stay unique. Revisions identify the authenticated operator session pseudonymously and preserve previous values, evidence positions and the decision fingerprint. Withdrawal removes linked revisions under the existing consent controls. Booked and declined outcomes cannot be recovered through this path. A loaded audio file and reviewer attestation cannot independently prove careful listening.

## Open the offline demonstration

Use the existing Windows operator account, project environment and Docker Desktop. In a PowerShell console at the repository root, run

```powershell
$env:GROWTH_PORT = '8770'
.\.venv\Scripts\python.exe -B -m app.booking
```

Open [the private operator launcher](../private/open-research-8770.html) in an isolated browser profile while the console is running. Use the local file from the project directory if your Markdown viewer blocks file links. Choose **Voice Studio**. Use **View voice simulations** to open the voice inbox in another tab. The operator launcher supplies workspace identity. It does not launch a research worker. The ordinary launcher does not authorize booking.

If Docker was stopped, start only the existing local database with `docker compose up -d --no-deps db`. The current workstation already has both S7 databases. Only on a new local installation with the existing paired workspace, run `python -B -m tools.booking_db` and `python -B -m tools.booking_db --stage` from the project virtual environment. Never replace a missing volume with an empty database paired to old credentials.

Stop with Ctrl+C. Restart using the same command and reopen the new private launcher. Visit [Voice simulations](http://127.0.0.1:8770/crm?view=voice) after authenticating. Only saved decisions survive as CRM records. An unfinished draft belongs to its original browser session. Do not retry an uncertain decision as a new role-play.

## Founder walkthrough

1. In the existing private Lead Intelligence and Outreach Studio views, show how ranked workplaces lead to three email and three LinkedIn drafts per company. Keep the eight research holds visible. Use only approved synthetic displays for screenshots. No outreach or new research.
2. Switch to Voice Studio. Explain that the fictional workplace is separate from the real shortlist. Open the voice inbox in a second tab before running the example.
3. Choose **Office Manager** and **Tasting · Canteen first**. Pick a date and a free time. The calendar belongs to Growth OS. The selection is provisional.
4. Choose **Run synthetic conversation**. Show the corrected headcount and attendance, canteen coverage, objections and Emma's scripted replies. Open **Evidence & corrections** to trace them back to numbered turns.
5. Explain the opportunity as a hypothesis about uncovered shifts. Expected participation remains unknown. Review the corrected appointment type, full date, year and Berlin time and the following unambiguous acceptance.
6. If needed, use **Correct workplace figures**. Changing an input clears the review checkbox. Only use corrections supported by the conversation. These overrides are separately labeled. They cannot change appointment evidence.
7. Check the approval box and choose **Book simulated tasting**. The success state appears only after a committed readback from local PostgreSQL. No invitation leaves the application.
8. Choose **Open CRM record**. Show status, summary, internal task, activity and the short booking reference. The second tab refreshes after a same-origin notification. If it already shows a case, its selection is preserved. Refresh or restart to demonstrate persistence.
9. Choose **New role-play**. The booked time is unavailable. Try **Demo · Pricing first** with another time. Try **Interested**, **Ambiguous times** or **Declined** without booking. Refusal suppresses the follow-up task. The synthetic withdrawal action removes the linked record and releases the test slot.
10. To demonstrate actual two-sided playback separately, use the [saved-review procedure](voice.md#reopen-the-last-saved-assessment-without-a-voice-call) in a separate private profile. Clearly identify it as previously saved assessment evidence. Never play it to an unauthorized audience. Do not screenshot, download, delete or promote that historical conversation. It has no confirmed year and no booking.

## Compare saved appointments

Open **CRM & Enquiries → Voice simulations**. The list starts with the latest reviewed conversation. A booked row leads with the Berlin appointment time, date and type. The smaller **Created** line records when the conversation was added, also in Berlin time. The dark green row with a check mark identifies the open commercial review.

Select **Upcoming appointments** to see only future bookings, earliest first. The server checks the start against its clock before pagination. Search and commercial status still apply. Select the filter again to return to all matching reviews. Refresh to remove times that have since passed.

For a read-only check, select one of two similar appointments with Enter, then choose **Refresh**. Confirm that the same time is selected in the list and review. A new matching record appearing in the list from another tab triggers a brief **New conversation added** notice. No appointment details travel over the tab notification channel.

## Review a new integrated conversation

In the authorized assessment view, use **Open CRM** to keep Voice simulations in another tab. Expand **Choose a time**, refresh availability, and select the proposed type and a free time. Note a second option. The selected time is a suggestion. The application does not send it to Emma, hold the slot or supply missing speech. Use **Change time or type** when necessary.

The readback checklist uses provisional captions. With no captions it is a reminder. A mark cannot prove hearing, agreement, availability or persistence. After settlement check each final field and any unresolved issues. Distinguish assent to incomplete speech from booking proof. Listen to both speakers. If the readback or response was interrupted, corrected, conditional or ambiguous, require a fresh complete exchange. Do not book if unsure.

Compare total staff, typical attendance, current usage and future demand separately. Quantities can be estimates. Verify supplier, preferences, cost concerns, interest and objections directly against the original buyer turns. An operator can correct a workplace figure or commercial detail before approval. Select the corresponding buyer turn for each edit. The service verifies the field, value and supporting buyer reference. The operator must verify the meaning. The encrypted reviewed version stores edits with the approval time and preserves original evidence. An edit cannot change appointment details, undo refusal or create a booking.

## Future live rehearsal · separate authorization required

Target 210 seconds with 28 seconds of contingency inside the unchanged 238-second cap. This is a proposed script, not a measured live result. Follow all [voice authorization gates](voice.md) first. Use one consenting role-player and headphones. Select two future free test slots with full dates from Growth OS. Keep the calendar visible. Do not invent availability or have Emma claim a completed reservation.

| Elapsed | Role-player cue and expected evidence |
|---|---|
| 0–25 s | Let Emma identify the AI, Bella&Bona and the simulation. Stop if disclosure or consent is missing. |
| 25–50 s | “We have 180 employees. About 90 are usually on site. We already have a canteen.” Pause for her response. |
| 50–80 s | “Our canteen closes at 2 PM. Late shifts miss lunch twice a week. Some people bring food from home.” |
| 80–115 s | “That sounds too expensive.” Let Emma respond. “Our employer contributes three euros per meal.” No unsupported discounts or guaranteed savings. |
| 115–140 s | “Correction, 75 people are usually on site. We’re interested in a tasting.” Skip the workforce correction if time is short. |
| 140–180 s | “I’d like a tasting on [weekday, month, day, four-digit year] at [HH:MM] Berlin time. Please read the whole appointment back.” If correcting the slot, interrupt and give the entire replacement including year and zone. |
| 180–210 s | Listen through the complete readback. Only if correct, say “Yes, I confirm.” End normally. Verify both voices in private playback, then review and approve in Growth OS. |

Allow time for responses. Prioritize both objections and the full appointment over extra questions. If Emma misses a detail, ask once for the complete readback. If uncertain, save without a booking. Do not infer the year, reconstruct speech or start another call. Transcript timing can reject overlap but cannot prove what the participant heard. Human verification remains mandatory.

## Operating contract

- Only the dedicated rehearsal server and an independently permitted new hosted assessment enable the scheduling surface. The saved-only launcher cannot book. The live path accepts a completed authenticated S6 review after settlement. It checks origin, owner, campaign, consent, active archive and evidence version. No provider settings changed.
- `build2.voice.outcome.v2` remains unchanged. `build2.commercial.v1` links to the source by server-derived identity and a protected reference. `build2.booking.v1` reflects a persisted decision. Synthetic input uses a separate scripted-turn source. Only synthetic cases include a full transcript in the new view.
- This is a single-operator assessment. A new private login reopens the stable assessment campaign for the same workspace. Changing city or persona invalidates pending access. Fresh authentication is required. Other workspaces and campaigns cannot access these rows. Pending approvals and audio remain restricted to the original session.
- The private CRM has two views. The inbound planner keeps its original adapter and schema. Voice records always use the local database on loopback port 54322. The stage and operator roles are separate. Workspace and run settings are transaction-local. All six S7 tables enforce row-level security. Windows CurrentUser DPAPI protects the credentials, review payloads and saved summaries. Calendar times, status, internal task text and minimal audit metadata are held locally in PostgreSQL.
- Slots are derived in Europe/Berlin. Defaults are weekdays, 09:00 to 17:00, two hours' notice, 14 calendar days including today, one resource and 30-minute slots. No holiday feed. Optional local environment settings are `BB_BOOKING_DAYS` (Monday 1 through Sunday 7, comma separated) and `BB_BOOKING_HOURS` (whole-hour range such as `10-16`). Missing and repeated local clock times are excluded. Test appointments store a UTC instant and the Berlin zone.
- The offer is bound to the conversation and expires after ten minutes. English evidence rules require a complete agent turn with a matching appointment type, unambiguous date including year, explicit clock and Berlin time, followed by clear assent. Use a matching weekday, month-first or day-first date, explicit four-digit year and either an unambiguous 24-hour clock or an hour with AM or PM. Ask for clarification of a bare hour. Wait for the complete question before answering. Overlap, ambiguous recognition, changes, missing timestamps in a live readback and unresolved flags prevent booking. The operator cannot override missing appointment proof.
- The application creates a pending review automatically. Approval locks the case and revalidates the slot. A unique active calendar cell and one appointment per case prevent duplicates. The appointment if applicable, status, encrypted summary, task if appropriate, activity and idempotency receipt commit together. Separate reads verify success. Only the original key with the exact same normalized decision can replay. Declines and explicitly complete coverage have no follow-up task. No commercial score, lead credit or revenue is assigned.
- The booking API is local, authenticated, JSON-only and CSRF-protected. Under `/api/v1/booking`, POST to `availability`, `practice` or `prepare`, `status`, `confirm`, `search`, `recording` or `withdraw`. The server validates appointment proof. A failed operation stays unconfirmed. Use **Check original result** after a lost response. If the slot was taken, obtain new agreement. Search covers the latest 500 matching reviewed records. BroadcastChannel signals refresh without carrying customer data.
- The CRM audio button reads only an already cached, authorized local recording from the same review. No signed URL enters the CRM. Synthetic examples have no recording or provider cost. Use the original voice controls for real consent withdrawal. A revoked archive blocks further reads. If local storage is unavailable during removal, verify deletion and the released slot before relying on the calendar. No automatic provider deletion.
- Scope limits include a single resource, no rescheduling after approval, no real contacts, no model-controlled calendar actions, limited deterministic English extraction and no new live proof. Loaded captions are provisional. A timing match does not establish playback completion. Unseen speech performance, interrupted provider speech and a genuine combined-objection rehearsal remain open.

## Offline verification

Run the following with the existing local database and installed Chromium. The database, bridge and browser tests use only the S7 stage. Browser images go under ignored `private/s72/browser/`.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q
node --test tests/intake.mjs
.\.venv\Scripts\python.exe -B -m tools.booking_db --stage
.\.venv\Scripts\python.exe -B -m tests.booking_db
.\.venv\Scripts\python.exe -B -m tests.amend_db
.\.venv\Scripts\python.exe -B -m tests.booking_bridge
.\.venv\Scripts\python.exe -B -m tests.booking_browser
```
