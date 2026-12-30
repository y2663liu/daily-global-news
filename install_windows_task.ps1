[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidatePattern('^[\p{L}\p{N}_-](?:[\p{L}\p{N}_. -]*[\p{L}\p{N}_-])?$')]
    [string]$TaskName = 'Daily Global News Report',
    [ValidatePattern('^(?:[01][0-9]|2[0-3]):[0-5][0-9]$')]
    [string]$RunAt = '08:30'
)

$ErrorActionPreference = 'Stop'
$Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$ScriptPath = Join-Path $PSScriptRoot 'daily_global_news.py'
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw 'Virtual environment missing. Run .\setup_windows.ps1 first.'
}
if (-not (Test-Path -LiteralPath $ScriptPath -PathType Leaf)) {
    throw 'Cannot find daily_global_news.py in the project directory.'
}

if (-not $PSCmdlet.ShouldProcess($TaskName, "Create daily task at $RunAt")) { return }
if (Get-ScheduledTask -TaskPath '\' | Where-Object { $_.TaskName -eq $TaskName }) {
    throw 'Task already exists. Choose another -TaskName or uninstall the existing task first.'
}

$At = [DateTime]::ParseExact($RunAt, 'HH:mm', [cultureinfo]::InvariantCulture)
$Task = @{
    TaskPath    = '\'
    TaskName    = $TaskName
    Description = 'Generate a daily global news report with daily_global_news.py.'
    Action      = New-ScheduledTaskAction -Execute $Python -Argument ('"{0}"' -f $ScriptPath) -WorkingDirectory $PSScriptRoot
    Trigger     = New-ScheduledTaskTrigger -Daily -At $At
    Settings    = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
}

Register-ScheduledTask @Task | Out-Null
Write-Host "Created task '$TaskName' for $RunAt local time."
