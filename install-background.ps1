param([switch]$Start)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = (Get-Command python.exe -ErrorAction Stop).Source
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonw)) { throw 'pythonw.exe is required' }
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute $pythonw -Argument ('"{0}" serve' -f (Join-Path $root 'service.py')) -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName 'Personal Agent Hub' -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'Local read-only sensors and Agent Hub' -Force | Out-Null
if ($Start) { Start-ScheduledTask -TaskName 'Personal Agent Hub' }
Get-ScheduledTask -TaskName 'Personal Agent Hub' | Select-Object TaskName,State
