$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

$python = Get-Command py -ErrorAction SilentlyContinue
if ($python) {
    & py -3 backend/app.py
    exit $LASTEXITCODE
}

$python = Get-Command python -ErrorAction SilentlyContinue
if ($python) {
    & python backend/app.py
    exit $LASTEXITCODE
}

Write-Error "Python 3 is required. Install Python 3.10 or later, then run this script again."
