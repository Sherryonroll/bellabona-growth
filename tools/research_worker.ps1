# Windows PowerShell 5.1. Pass the API credential through a private anonymous pipe.
param([switch]$Drain,[switch]$FirstFive,[Guid]$Run)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$root = Split-Path $PSScriptRoot
$path = Join-Path $root 'private\s3-preflight\tavily.dpapi'
$raw = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($path),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
try {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.WorkingDirectory = $root
    $info.FileName = Join-Path $root '.venv\Scripts\python.exe'
    $info.Arguments = '-B -m app.research.worker'
    if ($Run) { $info.Arguments += " --run $Run" }
    if ($Drain) { $info.Arguments += ' --drain' }
    if ($FirstFive) { $info.Arguments += ' --first-five --drain' }
    $info.UseShellExecute = $false
    $info.RedirectStandardInput = $true
    $proc = [Diagnostics.Process]::Start($info)
    $proc.StandardInput.BaseStream.Write($raw,0,$raw.Length)
    $proc.StandardInput.Close()
} finally {
    [Array]::Clear($raw,0,$raw.Length)
}
try {
    while (-not $proc.WaitForExit(500)) { }
    if ($proc.ExitCode -ne 0) { throw 'Worker stopped. Check local setup and queue.' }
} finally {
    if (-not $proc.HasExited) { $proc.Kill() }
    $proc.Dispose()
}
