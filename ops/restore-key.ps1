# Only for the original Windows user profile. Never overwrite an existing key.
param([switch]$VerifyOnly)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$backup = Join-Path $env:LOCALAPPDATA 'PDC-Recovery\pdc-20261226.dpapi'
$folder = Join-Path (Split-Path -Parent $PSScriptRoot) 'private\poco'
$target = Join-Path $folder 'recovery.key'
if (!(Test-Path -LiteralPath $folder -PathType Container)) {throw 'Prepare a restricted private/poco folder first'}
$data = [Security.Cryptography.ProtectedData]::Unprotect(
    [IO.File]::ReadAllBytes($backup), $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
try {
    if ($VerifyOnly) {
        $current = [IO.File]::ReadAllBytes($target)
        try {
            if ([Convert]::ToBase64String($current) -cne [Convert]::ToBase64String($data)) {throw 'Mismatch'}
        } finally { [Array]::Clear($current,0,$current.Length) }
        'DPAPI OK'
    } else {
        $stream = [IO.File]::Open($target,'CreateNew','Write','None')
        try { $stream.Write($data,0,$data.Length); $stream.Flush($true) }
        finally { $stream.Dispose() }
        'Restored. Verify against an encrypted backup.'
    }
} finally { [Array]::Clear($data,0,$data.Length) }
