# Testing and validation

[Setup](setup.md) · [Evaluation results](progress.md)

## Offline checks

Run from the root after installing the dependencies in [Setup](setup.md).

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
node --test tests/intake.mjs tests/pipeline.mjs
```

The Python suite uses deterministic examples, temporary files and provider doubles. The Node suite covers shared arithmetic, intake rules and pipeline projections. The repository review reproduced **1,120 Python passes and 10 Node passes** with the Windows Python environment and Node 26. The suites count different assertions and cover some of the same behavior.

## Standalone browser

Start the standalone server with `python -B -m app` using the project environment. On the prepared test system Ollama was running. In another terminal at the same root, after installing the matching Chromium browser, run

```powershell
node tests/e2e.cjs
```

Playwright opens a fresh context and the private login file. Default mode supplies an empty research summary, controlled analysis responses and synthetic microphone input. It exercises eight viewport widths, city and buyer controls, reload, keyboard interaction, cancellation, an unavailable model response, unsafe text rendering, local audio playback, release and permission denial. No microphone recording is uploaded. The optional service-backed flags are outside the clean-checkout test.

## Database isolation

The repository review ran `tests.booking_db`, `tests.amend_db` and `tests.booking_bridge` against a separate disposable PostgreSQL 17.12 container with synthetic state. An external harness directed provisioning and the stage connection to that instance. It exercised competing slots, duplicate saves, rollback, scoped access, immutable decisions, consent and withdrawal. Those modules expect a provisioned test database. Do not point them at a shared demonstration volume or a hosted connection.

## Full demonstration and providers

The frozen product evaluation covered **20 distinct Chromium script and argument combinations**, including 11 scripted outcomes and a nine-surface layout sweep at five sizes. These historical figures include UI and integration checks. They do not describe 20 clean-checkout browser tests.

The integrated scripts depend on the exact prepared layout, private assets and existing records. Some create fictional local bookings, tasks and render batches. Receipt and history scripts need specific authorization. Never run the whole scripts directory as a generic CI job. The private attended voice and genuine discovery routes require separate acceptance. A mocked transport or a saved recording cannot establish fresh provider success.
