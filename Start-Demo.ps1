[CmdletBinding()]
param([switch]$Check, [switch]$Unified, [switch]$Retest, [switch]$Emma, [switch]$History, [switch]$OriginalEmma)
if ($OriginalEmma -and !$Emma) {throw "Rollback requires -Emma -OriginalEmma."}
if ($History -and (!$Unified -or $Emma -or $Retest -or $Check)) {throw "Use -History separately."}
if ($Emma -and (!$Unified -or $Retest -or $Check)) {throw "Use -Emma only for a separate, attended Growth OS start."}
$ErrorActionPreference = 'Stop'
$previousBrowser = $env:PLAYWRIGHT_BROWSERS_PATH
Push-Location -LiteralPath $PSScriptRoot
try {
    $python = (Resolve-Path '..\..\..\.venv\Scripts\python.exe').Path
    $env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $env:LOCALAPPDATA 'ms-playwright'
    & $python -B -c "import fastapi,uvicorn,psycopg,pydantic_settings"
    if ($LASTEXITCODE) {throw 'Restore the prepared Python environment.'}
    node -e "require('fs').accessSync(require('playwright').chromium.executablePath())"
    if ($LASTEXITCODE) {throw 'Check local Node, Playwright and Chromium.'}
    # The existing local Deno container mounts only this read-only directory.
    foreach ($file in Get-ChildItem -LiteralPath 'supabase\functions' -Recurse -File) {
        $relative = $file.FullName.Substring($PSScriptRoot.Length + 1)
        $mounted = (Resolve-Path -LiteralPath (Join-Path '..\..\..' $relative)).Path
        if ([IO.File]::ReadAllText($file.FullName).Replace("`r`n","`n") -cne [IO.File]::ReadAllText($mounted).Replace("`r`n","`n")) {
            throw "Local intake differs from the reviewed build ($relative)."
        }
    }
    $ErrorActionPreference = 'Continue'
    docker --context desktop-linux info --format '{{.ServerVersion}}' 2>$null
    $ErrorActionPreference = 'Stop'
    if ($LASTEXITCODE) {
        docker desktop start --timeout 90
        if ($LASTEXITCODE) {throw 'Start Docker Desktop and retry.'}
    }
    foreach ($name in 'bb-s2-safe-db-1','bb-s82-isolated','bb-s2-safe-intake-1') {
        $state = docker --context desktop-linux inspect --format '{{.State.Running}}' $name
        if ($LASTEXITCODE) {throw "Missing $name. Restore the original paired workspace."}
        $port = @{'bb-s2-safe-db-1'=54322; 'bb-s82-isolated'=54329; 'bb-s2-safe-intake-1'=54321}[$name]
        $binding = docker --context desktop-linux inspect --format '{{json .HostConfig.PortBindings}}' $name | ConvertFrom-Json
        $ports = @($binding.PSObject.Properties | ForEach-Object { $_.Value })
        if ($ports.Count -ne 1 -or $ports[0].HostIp -ne '127.0.0.1' -or $ports[0].HostPort -ne "$port") {
            throw "Check the loopback binding for $name"
        }
        if ($state -ne 'true') {
            docker --context desktop-linux start $name
            if ($LASTEXITCODE) {throw "Cannot start $name"}
        }
        if ($name -ne 'bb-s2-safe-intake-1') {
            for ($n=0; $n -lt 35; $n++) {
                docker --context desktop-linux exec $name pg_isready -U postgres -q
                if (!$LASTEXITCODE) {break}
                Start-Sleep 1
            }
            if ($LASTEXITCODE) {throw "$name is unavailable"}
        }
        Write-Host "Ready   $name"
    }
    try {
        $models = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 -Method Get -MaximumRedirection 0
        if ('qwen3:4b' -notin $models.models.name) {throw 'No local model'}
        Write-Host 'Ready   Qwen 3 4B'
    } catch {Write-Warning 'Local AI unavailable. Use reviewed templates. Start Ollama for the AI lab.'}
    $mode = if ($Check) {'check'} else {'show'}
    if ($History) {& $python -B -m tools.attended --history}
    elseif ($OriginalEmma) {& $python -B -m tools.attended --original}
    elseif ($Emma) {& $python -B -m tools.attended}
    elseif ($Unified -and $Retest) {node tests/retest.cjs}
    elseif ($Unified) {node tools/growth.cjs $mode}
    else {node tools/demo.cjs $mode}
    if ($LASTEXITCODE) {throw 'Demo stopped. Check the last service message and retry.'}
} finally {
    $env:PLAYWRIGHT_BROWSERS_PATH = $previousBrowser
    Pop-Location
}

