# Offline only. Exercise the same entry point with masked-input test doubles.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $root 'tools\setup_retell.ps1')
$folder = 'private/retell-test-' + [guid]::NewGuid().ToString('N')
$directory = Join-Path $root $folder
$target = Join-Path $directory 'credentials.dpapi'
$script:synthetic = 'synthetic-' + [guid]::NewGuid().ToString('N')

function Read-Host {
    param([string]$Prompt, [switch]$AsSecureString)
    if (!$AsSecureString -or !$script:answers.Count) { throw 'Unexpected prompt.' }
    $script:prompts += $Prompt
    $answer = $script:answers.Dequeue()
    if (!$answer) { return [Security.SecureString]::new() }
    return ConvertTo-SecureString $answer -AsPlainText -Force
}

function Invoke-SetupCase([string[]]$Values, [bool]$Success, [string]$FolderName = $folder) {
    $script:answers = [Collections.Queue]::new()
    $script:prompts = @()
    foreach ($value in $Values) { $script:answers.Enqueue($value) }
    $before = if ([IO.File]::Exists($target)) { (Get-FileHash -LiteralPath $target).Hash }
    $ok = $false
    $output = try {
        Save-RetellPair $root $FolderName *>&1
        $ok = $true
    } catch { $_.Exception.Message }
    if (($output | Out-String).Contains($script:synthetic)) { throw 'Value disclosed.' }
    if ($ok -ne $Success -or $script:answers.Count) {
        throw "Unexpected result or prompt count on case $script:caseNumber. $output"
    }
    $after = if ([IO.File]::Exists($target)) { (Get-FileHash -LiteralPath $target).Hash }
    if (!$ok -and $before -ne $after) { throw 'Failed setup changed a stored credential.' }
    if ($ok -and (!$after -or $before -eq $after)) { throw 'Credential not saved.' }
    $script:caseNumber++
}

$script:caseNumber = 1
try {
    Invoke-SetupCase @() $false 'tools'
    Invoke-SetupCase @() $false ('unignored-retell-test-' + [guid]::NewGuid().ToString('N'))
    if ($script:prompts.Count) { throw 'Prompt before exclusion check.' }
    Invoke-SetupCase @('') $false
    Invoke-SetupCase @('../bad') $false
    Invoke-SetupCase @('agent_mock', '') $false
    Invoke-SetupCase @('agent_mock', "bad $synthetic") $false
    Invoke-SetupCase @('agent_mock', $synthetic) $true
    if ($prompts[0] -notmatch 'Agent ID' -or $prompts[1] -notmatch 'API key') { throw 'Wrong order.' }
    $cipher = [IO.File]::ReadAllBytes($target)
    if ([Text.Encoding]::ASCII.GetString($cipher).Contains($synthetic)) { throw 'Plaintext storage.' }
    $scope = [Security.Cryptography.DataProtectionScope]::CurrentUser
    $plain = [Security.Cryptography.ProtectedData]::Unprotect($cipher, $null, $scope)
    if ([Text.Encoding]::ASCII.GetString($plain) -cne ("agent_mock" + [char]10 + $synthetic)) {
        throw 'Credential pair mismatch.'
    }
    Invoke-SetupCase @('NO') $false
    Invoke-SetupCase @('REPLACE', 'new_mock', '') $false
    # Fail after writing ciphertext but before commit, without changing production code.
    & {
        function Assert-RetellRoundTrip([string]$Path, [byte[]]$Expected) {
            $script:injected = [IO.File]::Exists($Path)
            throw 'Test failure before atomic replacement.'
        }
        Invoke-SetupCase @('REPLACE', 'new_mock', $synthetic) $false
        if (!$script:injected) { throw 'Replacement did not reach verification.' }
    }
    Invoke-SetupCase @('REPLACE', 'new_mock', $synthetic) $true
    Assert-RetellAccess $target
    Assert-RetellAccess $directory
    $lock = [IO.FileStream]::new((Join-Path $directory 'setup.lock'), [IO.FileMode]::CreateNew,
        [IO.FileAccess]::Write, [IO.FileShare]::None, 1, [IO.FileOptions]::DeleteOnClose)
    try { Invoke-SetupCase @() $false } finally { $lock.Dispose() }
    $cipher[0] = $cipher[0] -bxor 1
    [IO.File]::WriteAllBytes($target, $cipher)
    $failed = $false
    try { Assert-RetellRoundTrip $target $plain } catch { $failed = $true }
    if (!$failed) { throw 'Corrupt ciphertext accepted.' }
    Invoke-SetupCase @('NO') $false
    if (@(Get-ChildItem -LiteralPath $directory -Force).Count -ne 1) { throw 'Temporary files left.' }
    Write-Output 'Offline credential tests passed.'
} finally {
    if ([IO.File]::Exists($target)) { [IO.File]::Delete($target) }
    if ([IO.Directory]::Exists($directory)) { [IO.Directory]::Delete($directory, $false) }
}
