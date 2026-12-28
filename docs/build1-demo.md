# Build 1 · private founder walkthrough

Allow 2 minutes 40 seconds. This is an offline demonstration. Use two isolated browser profiles so the loopback session cookies cannot replace each other. Keep both windows private. Do not follow external links, start workers, change allocations or click Discover companies.

## Prepare before presenting

Use the existing project virtual environment, local PostgreSQL, operator file and preserved private snapshots. Start in the repository root with the usual local environment. Keep BB_OPERATOR_URL and BB_RESEARCH_STAGE unset in the pilot shell. Never display a launch proof or share a launcher. The repository alone cannot reconstruct private evidence.

The disposable local stage is prepared. To reset it after a demonstration, stop the test servers, then run these synthetic checks **only on the configured disposable bb_s3_stage**. This changes test data. Stop on any failure.

```powershell
foreach ($suite in @('research_db','research_pipeline','commercial_db','assessment_db')) {
    .\.venv\Scripts\python.exe -B -m "tests.$suite"
    if ($LASTEXITCODE) { throw "Stage setup failed for $suite" }
}
```

Start each loopback server in its own terminal. Open each local HTML file in its own clean profile after the server starts. Choose **Lead Intelligence** after authentication.

| Profile | Terminal command | Private launcher |
|---|---|---|
| A · synthetic stage | `.\.venv\Scripts\python.exe -B -m tests.research_server` | `private/research/launch-8766.html` |
| B · real saved evidence | `.\.venv\Scripts\python.exe -B -m tests.research_server --pilot` | `private/research/launch-8767.html` |

Use the pilot for viewing and exporting only. It connects to the actual local research store. Keep the saved commercial run selected. Leave its review decisions untouched. For the regular authenticated application see [the operator launcher](research.md). Open the local workbook from `private/s4-final` in advance.

## Talk track

| Elapsed | Action and explanation |
|---|---|
| 0–20 s | **A** · Show the authenticated console, Nürnberg, Office Manager and the local minimum of 50. Point out the target, progress and discovered test companies. Explain that the saved run illustrates the research stages. No external search is running. |
| 20–55 s | Open **Evidence review**. Select **Replay evidence** once. Show the synthetic company, passage, source and the name beside the branch role. Enter “The branch role appears beside the name on the saved page.” Choose **Accept fact**. Open the decision history. P1 changes from 35 to 40 and coverage from 83% to 100%. The old reviewed shortlist disappears when its evidence changes. This test contributes zero real companies. |
| 55–75 s | Change City to Leipzig and tab out. Show the different saved company. Change Buyer to Procurement and show the separate empty scope. The same controls configure fresh runs. A new search would need separate authorization. |
| 75–110 s | **B** · Show Nuremberg and Office Manager. The saved campaign register contains 13 records. The separate **Founder shortlist** covers 159 consolidated labels across saved research. Open **Top ten and supporting evidence**. Inspect rank one and expand **Evidence and sources**. Show the dated references, public HR role, uncertain estimate and unknown canteen. Purchasing authority and interest remain unconfirmed. |
| 110–135 s | Select rank three. Contrast a larger workforce with a missing buyer. Explain why a lower P1 can rank first. Potential status and a public professional come before P1. Show **Scoring Methodology** and **Buying Signals** in the workbook. The old move and undated recruitment clue score zero for timing. The synthetic cases show six points for one event and ten for two. |
| 135–160 s | Use **Ranked CSV** and **Build 2 JSON** from the founder panel. Show the workbook's top ten and the JSON keys `records`, `draft_candidates`, `research_holds`, `draft_only` and `send_allowed`. Close with 28 supported sites, four potential customers, two draft candidates and zero complete records. No outreach has occurred. |

Stop each server with Ctrl+C. Keep downloads private. For a screen-only fallback use the synthetic screenshots in `private/s4-final/ui` and the saved workbook. Label this fallback as saved playback. No live discovery, model inference, provider balance check or delivery validation is part of the demo.
