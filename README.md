# Bella&Bona Growth Engine

Private Nuremberg assessment in simulation mode. Sprint 0 establishes the local tools and review workflow. There is no runnable application, database, deployment or local web URL yet.

## Check the prepared Windows workspace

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

All outreach and calls are simulated. No live delivery, real invitations or publishing. See [sprint progress](docs/progress.md) for verified checks and [approval rules](AGENTS.md) for the one-sprint workflow.
