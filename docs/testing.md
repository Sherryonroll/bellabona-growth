# Testing and validation

[Setup](setup.md) · [Evaluation results](progress.md)

## Offline checks

Run from the root after installing the dependencies in [Setup](setup.md).

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
node --test tests/intake.mjs tests/pipeline.mjs
```

The final Windows source review passed **1,168 Python tests**, **10 Node tests** and syntax checks on **86 JavaScript files**. Deterministic fixtures and temporary state cover prepaid reconciliation, usage throttling, duplicate requests, geographic evidence and manual workplace review. Counts cover different checks with some overlap.

## Standalone browser

Start the standalone server with `python -B -m app` using the project environment. On the prepared test system Ollama was running. In another terminal at the same root, after installing the matching Chromium browser, run

```powershell
node tests/e2e.cjs
```

Playwright opens a fresh context and the private login file. Default mode supplies an empty research summary, controlled analysis responses and synthetic microphone input. It exercises eight viewport widths, city and buyer controls, reload, keyboard interaction, cancellation, an unavailable model response, unsafe text rendering, local audio playback, release and permission denial. No microphone recording is uploaded. The optional service-backed flags are outside the clean-checkout test.

## Database isolation

The repository review ran `tests.booking_db`, `tests.amend_db` and `tests.booking_bridge` against a separate disposable PostgreSQL 17.12 container with synthetic state. An external harness directed provisioning and the stage connection to that instance. It exercised competing slots, duplicate saves, rollback, scoped access, immutable decisions, consent and withdrawal. Those modules expect a provisioned test database. Do not point them at a shared demonstration volume or a hosted connection.

## Full demonstration and providers

The prepared product evaluation previously covered 20 Chromium script and argument combinations. The final source review separately ran standalone Chromium and nine integrated script and argument combinations. A test harness resolved prepared local resources and isolated campaign writes. The discovery worker used synthetic employers and simulated provider responses. Checks included approval expiry, cancellation, interrupted writes, restart, city switching, rejection diagnostics, human workplace verification, reload and outreach holds.

Integrated tests require prepared assets and services. A clean checkout supports the standalone and unit checks above. Avoid running every browser script indiscriminately. Some rely on private state or write test records. Final live discovery and new voice conversations were outside the review.
