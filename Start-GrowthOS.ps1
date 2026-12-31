[CmdletBinding()]
param([switch]$Check, [switch]$Retest, [switch]$Emma, [switch]$History, [switch]$OriginalEmma)
& (Join-Path $PSScriptRoot 'Start-Demo.ps1') -Unified -Check:$Check -Retest:$Retest -Emma:$Emma -History:$History -OriginalEmma:$OriginalEmma
