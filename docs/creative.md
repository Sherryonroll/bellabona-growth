# Creative Studio · S8

Private assessment concepts only. Ten angles each support a static, four-card carousel and silent Reel. All review decisions remain with the operator. Keep assessment inputs, output media, screenshots, credentials and run data private.

## Open on the prepared Windows laptop

Use two PowerShell windows at the repository root. Keep the existing loopback Compose service running. Start the server once in the first window.

```powershell
.\.venv\Scripts\python.exe -B -m app.creative
```

Open the current private file from the second window.

```powershell
Start-Process -FilePath (Resolve-Path .\private\bb_s8\open.html).Path
```

Only this launcher on port 8868 binds the persistent campaign operator. The ordinary dashboard displays setup guidance. Reopening the same launch file authenticates the same operator and restores saved runs. Keep it private. After an hour, reopen it to renew the local session. Stop the foreground server with Ctrl+C after the queue is idle.

## Render and review

The gallery opens the latest completed full campaign when the most recent run is complete. **Open full campaign** returns to the saved set. **Recent runs** keeps the last 50 batches accessible. Open a row to see its actual hook, buyer, city, placement, revision and technical checks. Use card arrows and native playback. **Use this version as a draft** copies the settings. Editing disconnects the preview immediately. Saved files stay unchanged.

- Select the original source ID, then independently choose buyer, city, format, language, story, CTA, placement and visual variation. English and German presets switch locally. Auto uses the imported pairs and local word cues. For ambiguous text, choose the language. For a conflicting custom line, type the translation. Both language drafts stay in memory while switching. A reset discards the current source edits. A reload restores saved jobs only.
- **Render** queues the chosen format. **Create all three** uses the same source, hook, language and story for three outputs. Square art supports LinkedIn or Meta feed. Vertical film uses Meta Reels. The story suggestion falls back to the shared table. Select a different treatment explicitly when needed. Studio shows the buyer and city and keeps them in the manifest. The artwork omits targeting labels. City changes update the slug, identifiers and matching local copy. Review manual copy for old locations.
- **Original**, **Reverse cut** and **Detail first** change composition or shot sequence. Use Original for the photographic sandwich story. **Food only** excludes diners and human illustration. The sandwich is a fictional prop. In the finance story the inputs use the planner calculation for one selected Tuesday over four weeks. The 06-S meal count and 06-V contribution example track the inputs. The worker verifies integer cents and the rounded daily count against the existing planner. Custom copy takes priority. A stale numeric hook is held.
- **Campaign production** uses the versioned catalogue independently of the editor. For 03-S and 06-S the new default line can be replaced with **Use original**. The unchanged import stays attached as the source brief. Choose Deutsch or English, city and optional food-only. Use **Render full campaign (30)** or open the selection to check a subset. Each request snapshots the source brief, resolved settings, local hashes, attribution and revision. Join exports by `creative_id`. The `id` is the source and can repeat when one hook produces several formats. A different set needs a fresh request key.
- The worker surfaces frame progress and errors. The review ZIP from Studio includes the complete private operational manifest. The separate visual-review package uses a curated manifest with the same IDs, revisions and media hashes. Keep launch instructions, user paths, diagnostics and internal evidence outside that package. Retry isolated transient failures in place. A layout failure needs a shorter line. A new renderer version requires a fresh run. The ZIP is available for complete, hash-verified runs only. It contains media, contact sheets, storyboards and CSV/JSON manifests. Confirm claims, fictional staging, rights, brand, glyphs, timing and placement crops manually. No publication or approval action is wired.

## Local setup and recovery

Installed Playwright Chromium draws the original layered illustrations, animated props, localized typography and photo montage on Canvas. The worker pipes frames to FFmpeg with explicit full-to-limited range conversion and checks H.264, yuv420p, 30 fps, frame count, duration and full decode. The paired Manrope and Barlow Condensed fonts use OFL 1.1. Preserve the private kit inputs `lunch-A.png`, `lunch-B.png`, `BarlowCondensed_700Bold.ttf` and `barlow-OFL.txt` under `private/creative/full-assets/`. These files are hash-pinned. The two concept strips contain AI-generated fictional scenes and illustrative dishes. Use only for private review. No external generation, audio, scripts, fonts or model services are needed.

The operator database is `bb_s8`. Staging uses `bb_s8_stage`. Only the local database setup command `python -B -m tools.creative_db` (or its `--stage` form) provisions a fresh isolated database and restricted role. Preserve its matching ignored folder under `private/`, operator identity, Windows-protected credentials, original `briefs.csv` and database volume. Keep the original 30-row input out of Git. The server validates and reads it on restart. The worker locks and materializes one workspace-scoped job key at a time. Restart the launcher if the worker stops. An interrupted attempt is reclaimed into a new folder. Retry failed items individually up to three total attempts. A missing or altered export is blocked. Correct the cause and start a fresh run.

The paired local FFmpeg and ffprobe directory comes from `CREATIVE_BIN` or private `encoder.txt` in the matching operator folder. Use a trusted matching pair with libx264 support. Never distribute the binaries. The tested pair is application-bundled and may move after updates. Recheck a changed installation with `node tests/creative_smoke.cjs` after setting the local environment variable. The probe emits two clips under a private Unicode path.

## Tests and measurement

Use the existing virtual environment, `python -B -m pytest -q` and `node --test tests/intake.mjs`. With the isolated test database provisioned, run `python -B -m tests.creative_stage` and `python -B -m tests.creative_ui` sequentially. The staging browser suite starts and stops its own loopback server and worker, using synthetic data. Set PLAYWRIGHT_BROWSERS_PATH to the installed cache and CREATIVE_BIN to the verified encoder directory for direct Node tests.

`python -B -m tests.creative_layout` measures both languages for all 30 imported briefs and writes private layout proofs. The browser test modes full, english and hooks create real private jobs. Use only within authorized scope. The campaign-review mode checks history and the English request shape without submitting another campaign. `node tests/creative_exports.cjs <extracted-private-campaign-folder>` independently checks and decodes the complete set from the Studio review export, plays each MP4 and creates comparison sheets in checks/. Use a fresh private extraction for those tests.

Test the resignation hook against a second approved line in one audience and placement. Keep footage, budget, timing and CTA fixed. Record creative versions and set the sample size, window and minimum meaningful lift before measuring. Compare qualified companies per planner visit and spend per distinct qualified company. The planner preserves four UTM values at intake. It does not measure visits or spend. Qualification requires verified fit, a named buyer and genuine interest. Demo activity contributes zero. If evidence is insufficient, keep the control. Otherwise carry the winner forward, change one scene and assign a fresh composition revision. No live campaign or measured marketing result exists.
