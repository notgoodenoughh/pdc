$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$python = (Resolve-Path .venv\Scripts\pythonw.exe).Path
$work = (Get-Location).Path
$task = 'PDC-Encrypted-Backup'
if (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) { throw 'Задание PDC уже существует' }
$action = New-ScheduledTaskAction -Execute $python -Argument 'ops/watch.py daily' -WorkingDirectory $work
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 1)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Settings $settings -Principal $principal
