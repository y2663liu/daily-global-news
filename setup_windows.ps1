$ErrorActionPreference = 'Stop'
$Venv = Join-Path $PSScriptRoot '.venv'
$Python = Join-Path $Venv 'Scripts\python.exe'
$EnvFile = Join-Path $PSScriptRoot '.env'

if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    Write-Host 'Creating a Python virtual environment...'
    if (Get-Command py.exe -ErrorAction SilentlyContinue) {
        py.exe -3 -m venv $Venv
    } elseif (Get-Command python.exe -ErrorAction SilentlyContinue) {
        python.exe -m venv $Venv
    } else {
        throw 'Install Python 3.10 or newer and restart PowerShell.'
    }
    if ($LASTEXITCODE -ne 0) { throw 'Could not create .venv.' }
}

& $Python -c 'import sys; sys.exit(sys.version_info < (3, 10))'
if ($LASTEXITCODE -ne 0) { throw 'Use a virtual environment with Python 3.10 or newer.' }

& $Python -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }

if (-not (Test-Path -LiteralPath $EnvFile)) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot '.env.example') -Destination $EnvFile
}

Write-Host 'Setup complete. Reports are saved as local Markdown by default.'
Write-Host 'Set OPENAI_API_KEY in .env before running the report.'
Write-Host 'Run .\run_once.ps1 to generate a report.'
