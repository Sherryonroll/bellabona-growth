[CmdletBinding()]
param([switch]$Check)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $mode = if ($Check) { 'check' } else { 'review' }
    & ..\..\..\.venv\Scripts\python.exe -B -X utf8 -c "from tools.unified import configure; configure(True); import runpy; runpy.run_module('tools.discovery951',run_name='__main__')" $mode
    if ($LASTEXITCODE) { throw 'Discovery unavailable or stopped. Check Discover.' }
} finally {
    Pop-Location
}
