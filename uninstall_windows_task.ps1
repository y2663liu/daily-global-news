[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidatePattern('^[\p{L}\p{N}_-](?:[\p{L}\p{N}_. -]*[\p{L}\p{N}_-])?$')]
    [string]$TaskName = 'Daily Global News Report'
)

$ErrorActionPreference = 'Stop'
$Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$ScriptPath = Join-Path $PSScriptRoot 'daily_global_news.py'
$Task = Get-ScheduledTask -TaskPath '\' -TaskName $TaskName

# A matching task name alone does not identify this copy of the project.
if ($Task.TaskName -ne $TaskName -or $Task.TaskPath -ne '\' -or
    @($Task.Actions).Count -ne 1 -or
    $Task.Actions[0].Execute -ne $Python -or
    $Task.Actions[0].Arguments -ne ('"{0}"' -f $ScriptPath) -or
    $Task.Actions[0].WorkingDirectory -ne $PSScriptRoot) {
    throw 'This task does not match the current project. No changes made.'
}

if ($PSCmdlet.ShouldProcess($TaskName, 'Remove scheduled task')) {
    Unregister-ScheduledTask -InputObject $Task -Confirm:$false
    Write-Host "Removed task '$TaskName'."
}
