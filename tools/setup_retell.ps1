# Windows only. This script never loads the application or connects to Retell.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security

function Assert-RetellIgnored([string]$Root, [string]$Folder) {
    $top = git --no-optional-locks -C $Root rev-parse --show-toplevel 2>$null
    if ($LASTEXITCODE -ne 0 -or [IO.Path]::GetFullPath($top) -ne $Root) { throw 'Wrong repository.' }
    $tracked = git --no-optional-locks -C $Root ls-files -- "$Folder/" 2>$null
    if ($LASTEXITCODE -ne 0 -or $tracked) { throw 'Tracked directory.' }
    foreach ($name in @('', 'credentials.dpapi', 'setup.lock', 'probe.tmp')) {
        git --no-optional-locks -C $Root check-ignore -q -- "$Folder/$name" 2>$null
        if ($LASTEXITCODE -ne 0) { throw 'Missing exclusion.' }
    }
}

function Assert-RetellAccess([string]$Path) {
    $item = Get-Item -Force -LiteralPath $Path
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unsafe link.' }
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl = Get-Acl -LiteralPath $Path
    $rules = $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])
    if ($acl.GetOwner([Security.Principal.SecurityIdentifier]) -ne $sid -or
        ($item.PSIsContainer -and !$acl.AreAccessRulesProtected) -or
        $rules.Count -ne 1 -or $rules[0].IdentityReference -ne $sid -or
        $rules[0].AccessControlType -ne 'Allow' -or $rules[0].FileSystemRights -ne 'FullControl') {
        throw 'Unexpected permissions.'
    }
}

function Initialize-RetellDirectory([string]$Path) {
    $parent = Get-Item -LiteralPath (Split-Path -Parent $Path) -Force
    if ($parent.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unsafe parent.' }
    if (!(Test-Path -LiteralPath $Path)) {
        $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
        $acl = [Security.AccessControl.DirectorySecurity]::new()
        $acl.SetOwner($sid)
        $acl.SetAccessRuleProtection($true, $false)
        $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
            $sid, 'FullControl', 'ContainerInherit, ObjectInherit', 'None', 'Allow'))
        if ($PSVersionTable.PSEdition -eq 'Desktop') {
            [void][IO.Directory]::CreateDirectory($Path, $acl)
        } else {
            [IO.FileSystemAclExtensions]::Create([IO.DirectoryInfo]::new($Path), $acl)
        }
    }
    Assert-RetellAccess $Path
}

function Read-RetellField([string]$Prompt, [switch]$Identifier) {
    $secret = $null
    $bytes = $null
    $ptr = [IntPtr]::Zero
    try {
        $secret = Read-Host $Prompt -AsSecureString
        if (!$secret.Length -or $secret.Length -gt 4096) { throw 'Invalid size.' }
        $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
        $bytes = [byte[]]::new($secret.Length)
        for ($i = 0; $i -lt $bytes.Length; $i++) {
            $n = [Runtime.InteropServices.Marshal]::ReadInt16($ptr, 2 * $i)
            if ($n -lt 33 -or $n -gt 126 -or
                ($Identifier -and [char]$n -cnotmatch '^[A-Za-z0-9_-]$')) { throw 'Invalid character.' }
            $bytes[$i] = $n
        }
        $result = $bytes
        $bytes = $null
        return ,$result
    } finally {
        if ($ptr -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
        if ($null -ne $secret) { $secret.Dispose() }
        if ($null -ne $bytes) { [Array]::Clear($bytes, 0, $bytes.Length) }
    }
}

function Assert-RetellRoundTrip([string]$Path, [byte[]]$Expected) {
    $check = $null
    try {
        $check = [Security.Cryptography.ProtectedData]::Unprotect(
            [IO.File]::ReadAllBytes($Path), $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
        if (![Linq.Enumerable]::SequenceEqual([byte[]]$check, $Expected)) { throw 'Mismatch.' }
    } finally {
        if ($null -ne $check) { [Array]::Clear($check, 0, $check.Length) }
    }
}

function Save-RetellPair([string]$Root, [string]$Folder) {
    $directory = Join-Path $Root $Folder
    $destination = Join-Path $directory 'credentials.dpapi'
    $temp = Join-Path $directory ([guid]::NewGuid().ToString('N') + '.tmp')
    $lock = $agent = $key = $pair = $confirmation = $null
    $created = $false
    $failure = 'Cannot verify Git exclusions. Check the repository and private directory.'
    try {
        Assert-RetellIgnored $Root $Folder
        $failure = 'Private folder unavailable or unsafe. Use the same Windows account and close other setup windows.'
        Initialize-RetellDirectory $directory
        $lock = [IO.FileStream]::new((Join-Path $directory 'setup.lock'), [IO.FileMode]::CreateNew,
            [IO.FileAccess]::Write, [IO.FileShare]::None, 1, [IO.FileOptions]::DeleteOnClose)
        $replace = Test-Path -LiteralPath $destination
        if ($replace) {
            Assert-RetellAccess $destination
            $original = (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash
            $failure = 'Replacement cancelled. Existing credentials preserved.'
            $confirmation = Read-RetellField 'Credentials exist. Type REPLACE to overwrite both, or press Enter to cancel'
            if (![Linq.Enumerable]::SequenceEqual($confirmation, [Text.Encoding]::ASCII.GetBytes('REPLACE'))) {
                throw 'Cancelled.'
            }
        }
        $failure = 'Invalid or missing Agent ID. Use only letters, digits, underscores and hyphens.'
        $agent = Read-RetellField 'Retell Agent ID' -Identifier
        $failure = 'Invalid or missing API key. Use a distinct printable ASCII value without spaces.'
        $key = Read-RetellField 'Retell API key'
        if ([Linq.Enumerable]::SequenceEqual($agent, $key)) { throw 'Duplicate input.' }

        # One CurrentUser blob for both fields. RETELL_AGENT_ID, LF, RETELL_API_KEY.
        $failure = 'Local encryption or verification failed. No credentials were replaced.'
        $pair = [byte[]]::new($agent.Length + 1 + $key.Length)
        $agent.CopyTo($pair, 0)
        $pair[$agent.Length] = 10
        $key.CopyTo($pair, $agent.Length + 1)
        $cipher = [Security.Cryptography.ProtectedData]::Protect(
            $pair, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
        $stream = [IO.File]::Open($temp, 'CreateNew', 'Write', 'None')
        $created = $true
        try {
            $stream.Write($cipher, 0, $cipher.Length)
            $stream.Flush($true)
        } finally { $stream.Dispose() }
        Assert-RetellAccess $temp
        Assert-RetellRoundTrip $temp $pair
        $failure = 'Storage checks failed or the destination changed. Setup stopped.'
        Assert-RetellIgnored $Root $Folder
        Assert-RetellAccess $directory
        if ($replace) {
            Assert-RetellAccess $destination
            if ((Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -ne $original) {
                throw 'Changed during setup.'
            }
            [IO.File]::Replace($temp, $destination, [System.Management.Automation.Language.NullString]::Value)
        } else {
            [IO.File]::Move($temp, $destination)
        }
        $created = $false
    } catch {
        throw $failure
    } finally {
        foreach ($buffer in @($confirmation, $agent, $key, $pair)) {
            if ($null -ne $buffer) { [Array]::Clear($buffer, 0, $buffer.Length) }
        }
        try { if ($created) { [IO.File]::Delete($temp) } }
        finally { if ($null -ne $lock) { $lock.Dispose() } }
    }
    Write-Output 'Retell Agent ID stored successfully.'
    Write-Output 'Retell API credential stored successfully.'
    Write-Output 'DPAPI encryption verified.'
    Write-Output 'Git exclusion verified.'
    Write-Output 'Ready for connection verification.'
}

if ($MyInvocation.InvocationName -ne '.') {
    try { Save-RetellPair (Split-Path -Parent $PSScriptRoot) 'private/retell' }
    catch {
        [Console]::Error.WriteLine($_.Exception.Message)
        exit 1
    }
}
