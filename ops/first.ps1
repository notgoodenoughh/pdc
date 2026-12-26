param([Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{64}$')][string]$Release)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$python = (Resolve-Path .venv\Scripts\python.exe).Path
function Invoke-PdcStep {
    & $python @args
    if ($LASTEXITCODE -ne 0) { throw "PDC step failed: $args" }
}
$actual = & $python ops/control.py pack
if ($LASTEXITCODE -ne 0 -or $actual -cne $Release) { throw 'Release mismatch' }
Invoke-PdcStep qa/release.py
Invoke-PdcStep ops/control.py packages
Invoke-PdcStep ops/control.py prepare
Invoke-PdcStep ops/control.py upload --release $Release
Invoke-PdcStep ops/control.py activate --release $Release
Invoke-PdcStep ops/control.py owner
for ($attempt = 0; $attempt -lt 12; $attempt++) {
    Start-Sleep -Seconds 3
    & $python ops/control.py check
    if ($LASTEXITCODE -eq 0) { break }
}
if ($LASTEXITCODE -ne 0) { throw 'HTTPS check failed' }
Invoke-PdcStep ops/accept.py
Invoke-PdcStep ops/control.py backup
