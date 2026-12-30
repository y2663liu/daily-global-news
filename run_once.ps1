$ErrorActionPreference = 'Stop'
$Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$ScriptPath = Join-Path $PSScriptRoot 'daily_global_news.py'

if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw 'Virtual environment missing. Run .\setup_windows.ps1 first.'
}

& $Python $ScriptPath @args
exit $LASTEXITCODE
