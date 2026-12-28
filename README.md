# Bella&Bona Growth OS

**Build 4 is complete and public.** The [Office Lunch Planner](https://bellabona-lunch-planner.pages.dev/) is an independent bilingual assessment demo for fictional data only. Cloudflare Pages serves the calculator. Supabase handles verified submissions and creates private follow-up tasks. The private dashboard stays local.

Read the [project handover](docs/HANDOVER.md) for verified milestones and remaining checks. [Lead Intelligence](docs/research.md) adds private discovery, worker recovery, evidence and review in S3. Ranking and export remain in S4.

For local submission tests, start the isolated Compose stack in the [S2 operator guide](docs/planner.md). The calculator and console can run independently during a storage outage. Keep automated tests off the public intake.

Private city-launch assessment. The internal dashboard starts in Nuremberg with Office Manager selected. The target is 20 qualified companies in 30 days. The overview reads the latest scoped research for discovery, research and buyer counts. Synthetic tests and private research never create qualified leads.

## Run locally

Use the prepared Windows PowerShell 5.1 workspace. In one terminal at the project root run

```powershell
.\.venv\Scripts\python.exe -m app
```

In a second terminal at the same location run

```powershell
Start-Process .\private\open.html
```

For the persisted research workspace, open the separate private research launcher described in [research operations](docs/research.md). The regular launcher opens a fresh workspace. Non-default ports append the port number to both launcher names.

The private launch file signs the browser into [the loopback dashboard](http://127.0.0.1:8765/). Open it once per session. A direct visit before sign-in returns HTTP 401. Keep the file private. It contains a random access token for this process. Anyone with local access to that file can sign in. The HttpOnly session lasts one hour. Reopening the file starts a fresh campaign session. Reload other tabs after signing in again.

Use one local process. Ctrl+C in the first terminal stops it, invalidates the login and clears temporary state. No database or external provider is required for startup. The model check uses local Ollama. With the service stopped, the console remains usable and analysis reports an error.

## Try it

1. Change the city or buyer. The city controls the sample evidence and illustration. A new city gets a fresh run and clears the previous result. A buyer change creates a revision within the run. Custom text stays in memory across sample changes. Changing city or reloading discards it after confirmation.
2. Choose **Active hiring** and **Analyse**. Inspect the 180 local employees, unknown canteen and buyer, source IDs, classifications and validated JSON. **Global headcount** keeps the site count unknown. **Conflicting estimates** preserves both values.
3. Compare **Recruitment in German** with **Hybrid attendance**. Follow an evidence link to its statement. Try **Embedded instruction** to inspect the warning. No role, hiring signal or estimate establishes a named buyer or genuine interest.
4. Use **Test microphone** only with consent. Record yourself for up to ten seconds, stop, listen and discard. Audio stays in the tab. Closing the dialog releases the sample. This checks local capture and playback only.

## City artwork

The server validates 2–48 Unicode characters after trimming and NFC normalization. Use letters with optional combining marks and single spaces or hyphens between words. Explicit aliases include Nürnberg, München and Köln. Other accents stay significant. The server serializes changes by revision and the browser applies accepted responses in order, coalescing rapid input. A buyer change preserves the scene.

The local [SVG library](app/templates/skyline.html) and [renderer](app/static/js/city.js) combine eight authored landmarks with seeded districts, roofs, windows, trees, a street and a lunch van. Try Cottbus or Leipzig, then Malmö and Bad Homburg for two uncurated examples. The lowercased canonical name seeds a 32-bit generator. A new group replaces the previous one without a city cache. Names never become SVG markup or resource identifiers. These are stylised scenes. They imply neither coverage nor geographic accuracy. The app needs the loopback server to change campaign, but drawing itself works offline.

## Dependencies and checks

[requirements.txt](requirements.txt) pins the tested Python 3.12 environment. FastAPI and Uvicorn serve the local API, Jinja2 renders the page, Pydantic and Pydantic Settings validate contracts and configuration, HTTPX talks to Ollama and pytest runs the tests. The remaining pins support those packages. Manrope Latin is bundled locally from @fontsource-variable/manrope 6.0.0 under the [SIL Open Font License](app/static/assets/Manrope-OFL.txt). The assessment wordmark and skyline are original illustrations.

For a fresh workspace only, prepare a Python 3.12 virtual environment and restore the locked tools. The prepared machine already has these.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci
.\node_modules\.bin\playwright.cmd install chromium
```

Run the deterministic suite with no model or browser required. Run the separate live evaluation with the app stopped and Ollama serving the local model. It makes 15 requests and writes validated synthetic results to ignored `private/evaluation.json`.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m tests.live
```

For broader evaluation use a new alphabetic label per run. A–T run three times, with two successive calls in T, for 63 model requests when all reach inference. The holdout label runs the five separate paraphrases once and refuses to overwrite an existing report. Use it only after freezing a candidate. Repeated evaluation on known paraphrases cannot measure unseen performance. Reports in ignored `private/evaluations/` include factual differences, parsing, rejections and timings. Inspect those outcomes separately from the process exit code. Keep live runs sequential.

```powershell
.\.venv\Scripts\python.exe -m tests.evaluate comparison
.\.venv\Scripts\python.exe -m tests.evaluate holdout
```

With the app running, use the following browser tests. The first suite uses a synthetic microphone and intercepts failure scenarios. Its live flag adds one real local analysis. The review suite checks nine layouts, campaign races, two browser contexts and offline artwork. Its live flag adds six real analyses. Captures go to ignored `private/screenshots/` and `private/fix/`.

```powershell
node tests/e2e.cjs
node tests/e2e.cjs --live
node tests/review.cjs --live
```

## Local API and safeguards

| Route | Contract |
|---|---|
| `POST /session` | Private file launch with process token. Starts an isolated in-memory session. |
| `GET /` | Authenticated dashboard with CSRF token and current campaign revision. |
| `GET /api/v1/health` | Backend, environment and simulation status. |
| `GET /api/v1/health/ollama` | Service and model inventory check. No inference. |
| `GET /api/v1/campaign` | City, persona, run and revision. |
| `PUT /api/v1/campaign` | Supply city, persona and current revision. Returns the accepted campaign with matching scenarios. Stale writes return 409. |
| `GET /api/v1/intelligence/scenarios` | Seven synthetic cases for the current city and revision. |
| `POST /api/v1/intelligence/analyse` | Supply text, current revision and a new submission UUID. Returns validated facts, classifications, citations, review state and timing. |

JSON writes require the exact local Origin, session cookie and `X-CSRF-Token` from the dashboard. Each response includes `X-Request-ID`. Errors contain `error.code`, `error.message` and `request_id`. Typical responses include 401/403 for access, 409 for stale or repeated requests, 413/422 for input limits, 429 for busy or exhausted sessions and 502/503/504 for invalid output, unavailable service or timeout.

Server environment variables default to `GROWTH_PORT=8765`, `OLLAMA_BASE_URL=http://127.0.0.1:11434` (fixed loopback allowlist) and `OLLAMA_MODEL=qwen3:4b`. Only use local models. No API keys are needed. Access logging and proxy headers are disabled.

The lab supports a bounded English and German grammar, including mixed statements. Use 1–8 short statements, up to 900 characters and 1,200 UTF-8 bytes. Unrecognized text is withheld from inference and can suppress useful facts in the same submission. Suspicious clauses are quarantined. Decision-maker names stay null. The selected persona can suggest a role to check alongside local hiring. An explicit office management responsibility can suggest Office Manager. Those are internal suggestions only. Comparisons support the first fictional “Company Name” and stop at a recognized different company. Submit one company at a time. This is a conservative exercise with limited paraphrase coverage.

Code identifies admissible claims and candidate quantities before inference. Qwen classifies each record and copies its number or null. Code independently requires exact agreement before accepting any result. Site staff, global and country totals, capacity, Tuesday attendance and projections stay separate. Conflicting counts remain disputed. Verified here means agreement with synthetic input only. The client checks the run, revision, buyer, submission and validation status before displaying a response.

Each request has a fresh evidence map. Qwen classifies the records using a restricted Pydantic schema with thinking and streaming disabled. The model has 4,096 context tokens, a 512-token generation cap and temperature 0.1. Application code checks source IDs, numbers and labels, resolves conflicts and selects an internal action. One generation can run at a time. Busy requests are rejected immediately, so queue time is zero. No automatic retries or repairs. The service deadline is 50 seconds. Timing distinguishes pre-request residency, reported load and generation, validation and service duration. The UI also measures the browser round trip.

## Verify the prepared Windows workspace

Run these commands from the repository root in Windows PowerShell 5.1. They use the existing virtual environment, local Playwright installation, Chromium cache and running Ollama service.

```powershell
git status --short --branch
.\.venv\Scripts\python.exe --version
node --version
npm.cmd --version
.\node_modules\.bin\playwright.cmd --version
node -e "require('playwright').chromium.launch().then(async b => { console.log('Chromium', b.version()); await b.close() })"
ollama list | Select-String 'qwen3:4b'
git check-ignore -v -- .env exports/sample.csv recordings/sample.wav reference/CASE_BRIEF.md .venv/pyvenv.cfg
```

Expect `main`, Python 3.12, Node.js 26, npm, Playwright 1.66.1, a Chromium version, a local model entry and five matching ignore rules. The npm lock pins browser tooling. The skills lock records three optional skill sources. Local installations and private references stay on the development machine.

## Keep the assessment private

Use fictional examples. Keep credentials in local server settings and put research, generated leads, recordings and test evidence under `private/`. Inspect every proposed file before staging. Ignore rules cannot detect secrets embedded in source files.

All outreach and calls are simulated. No live delivery, real invitations or campaign publishing. Only the reviewed assessment planner is public. See [sprint progress](docs/progress.md) for verified checks and [approval rules](AGENTS.md) for the one-sprint workflow.
