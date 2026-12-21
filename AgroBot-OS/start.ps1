[CmdletBinding()]
param([switch]$Install)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if ($Install -or !(Test-Path -LiteralPath $python)) {
    if (!(Test-Path -LiteralPath $python)) { python -m venv (Join-Path $root '.venv'); if ($LASTEXITCODE) { throw 'Virtual environment creation failed' } }
    & $python -m pip install -r (Join-Path $root 'backend\requirements.txt')
    if ($LASTEXITCODE) { throw 'Python dependency installation failed' }
    Push-Location (Join-Path $root 'frontend')
    try { npm ci; if ($LASTEXITCODE) { throw 'npm ci failed' }; npm run build; if ($LASTEXITCODE) { throw 'Frontend build failed' } }
    finally { Pop-Location }
}
if (!(Test-Path -LiteralPath (Join-Path $root 'frontend\dist\index.html'))) { throw 'Frontend build missing. Run start.ps1 -Install.' }
$env:AGROBOT_SIMULATION_MODE = 'true'
$env:AGROBOT_HOST = '127.0.0.1'
$env:AGROBOT_AUTH_ENABLED = 'false'
Write-Host 'AgroBot OS 2.0 simulation is starting at http://localhost:8000'
Push-Location (Join-Path $root 'backend')
try { & $python -m uvicorn main:app --host 127.0.0.1 --port 8000 }
finally { Pop-Location }
