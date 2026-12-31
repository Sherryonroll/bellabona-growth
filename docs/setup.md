# Setup and execution

[Overview](../README.md) · [Verification](testing.md) · [Dependencies](technology-stack.md)

## 1. Inspect a clean checkout

Use PowerShell on Windows with Python 3.12 and Node.js. The assessment used Node 26. The following commands assume the Python launcher is installed. If you have only `python`, check its version and use `python -m venv .venv` instead.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
node --test tests/intake.mjs tests/pipeline.mjs
```

The tests use synthetic data. They require no vendor keys. For the standalone browser check, install the locked Node packages and the corresponding Chromium browser. Dependency installation may need network access.

```powershell
npm.cmd ci --ignore-scripts --no-audit --no-fund
.\node_modules\.bin\playwright.cmd install chromium
.\.venv\Scripts\python.exe -B -m app
```

Leave that terminal running. In another PowerShell window at the same repository root, open the generated login file privately.

```powershell
Start-Process -FilePath (Resolve-Path .\private\open.html).Path
```

This standalone server listens on `127.0.0.1:8765`. The file signs you in. Do not copy it or share the session. Stop the process with Ctrl+C. A direct unauthenticated visit is expected to fail. The standalone dashboard exposes a limited workspace. Without paired storage, research can report unavailable and saved campaigns, bookings and rendering are unavailable.

For local inference, start an existing Ollama installation with `qwen3:4b` on `127.0.0.1:11434`. Use `ollama list` to confirm the model. The dashboard can open without it. Real model inference requires local memory and a working service. The offline browser check substitutes model responses.

## 2. Operate the prepared demonstration

Only on the original provisioned workstation, close the previous launcher and run this command from the **outer project directory**.

```powershell
& .\private\S9\Development\Start-GrowthOS.ps1
```

The startup script verifies a specific directory layout, the parent virtual environment, Node dependencies, mounted intake source and existing loopback services. It opens one authenticated dashboard at port 8787. Closing the window stops the application and leaves shared Docker services running. Use the same command with `-Check` for a local diagnostic.

| Requirement | Why it matters |
|---|---|
| Windows operator profile and PowerShell | DPAPI-protected resources belong to the authorized operator. A copied encrypted file alone is insufficient. |
| Docker Desktop with the desktop-linux context | The launcher checks an existing PostgreSQL 17 service on 54322, an isolated research service on 54329 and Deno intake on 54321. [Compose](../compose.yaml) describes only the planner pair and expects private environment files. |
| Paired databases and Windows resources | Restricted roles, verified publication, user scopes and historical workspaces are provisioned separately. An empty database does not supply these records. |
| Local AI and rendering | Ollama with Qwen3 4B, Playwright Chromium, approved FFmpeg and ffprobe binaries, the restricted brief CSV and approved fonts and artwork. |
| Byte integrity | Keep checkout line endings and pinned inputs intact. A failed fingerprint check is a reason to compare against the reviewed source. Do not recreate the pin to bypass a mismatch. |

The repository includes launchers for inspection. Placing the checkout in a similarly named directory is insufficient. There is no general one-command installer.

## 3. Optional services

[.env.example](../.env.example) names configuration boundaries. It is a reference, never a shared credentials file. Leave the hosted reader unset during local testing. The repository substitutes a non-operational project reference in hosted identity checks and their tests. The prepared application and public deployment retain their own settings.

A hosted operator needs independently verified project identity, TLS trust material, least-privilege roles and reviewed secrets. Attended research and voice require separate operator credentials, active permissions and available funds. Never use an assessment clone to invoke a real provider, populate hosted tables or publish a campaign.
