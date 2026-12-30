param([Parameter(Mandatory=$true)][ValidateSet('A','B','C','D','E')][string]$Phase)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if ((Get-Location).Path -ne $root) { throw 'Start in the isolated worktree.' }
$order=(Get-Content -Raw -LiteralPath "../S82-Regional-Recovery/Evidence/Order-$Phase.json" | ConvertFrom-Json).order
if (!$order -or $env:BB_CONTROLLED_ORDER -ne $order) { throw 'Select the approved order.' }
$payload=@'
import sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from app.research.lead_worker import main
main()
'@
$info=[System.Diagnostics.ProcessStartInfo]::new()
$info.WorkingDirectory=(Get-Location).Path
$info.FileName=(Resolve-Path '../../.venv/Scripts/python.exe').Path
$info.UseShellExecute=$false
$info.CreateNoWindow=$true
$info.RedirectStandardInput=$true
foreach ($arg in @('-I','-B','-c',$payload)) { $info.ArgumentList.Add($arg) }
$info.Environment['BB_RECOVERY_STAGE']='1'
$info.ArgumentList.Add('--live-order')
$info.ArgumentList.Add($order)
$info.Environment['BB_CITY_PROGRAM']='8.2D'
$raw=$null
$proc=$null
try {
 $path=(Resolve-Path -LiteralPath '../s3-preflight/tavily.dpapi').Path
 $raw=[Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($path),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
 $proc=[System.Diagnostics.Process]::Start($info)
 $proc.StandardInput.BaseStream.Write($raw,0,$raw.Length)
 $proc.StandardInput.Close()
} catch {throw 'Protected worker launcher unavailable.'}
finally {if($raw){[array]::Clear($raw,0,$raw.Length)}}
try { $proc.WaitForExit(); if ($proc.ExitCode -ne 0){exit $proc.ExitCode} } finally { $proc.Dispose() }
