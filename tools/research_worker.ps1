# Windows PowerShell 5.1. Pass the API credential through a private anonymous pipe.
param([switch]$Drain,[switch]$FirstFive,[Guid]$Run,[switch]$Pilot,[switch]$Balance,[ValidateRange(1,4)][int]$Slot,[ValidateRange(1,30)][int]$Market,[ValidateRange(1,18)][int]$Focus,[ValidateRange(1,30)][int]$Workforce,[ValidateRange(1,45)][int]$Verify)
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
    if ($Balance) { $info.Arguments += ' --balance' }
    if ($Pilot) { $info.Arguments += ' --pilot' }
    if ($Run) { $info.Arguments += " --run $Run" }
    if ($Slot) { $info.Arguments += " --slot $Slot" }
    if ($Market) { $info.Arguments += " --market $Market" }
    if ($Verify) { $info.Arguments += " --verify $Verify" }
    if ($Workforce) { $info.Arguments += " --workforce $Workforce" }
    if ($Focus) { $info.Arguments += " --focus $Focus" }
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
