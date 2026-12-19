# Starts Alfred at login and again after the laptop wakes from sleep, as a Windows scheduled task
# named "Alfred". Running under Task Scheduler also keeps him alive when the app that started him
# closes. start_alfred.ps1 refuses to start twice, so extra triggers are harmless.
#   powershell -ExecutionPolicy Bypass -File <Alfred folder>\alfred-root\scripts\install_autostart.ps1
# Removed by uninstall_alfred.ps1 (or: Unregister-ScheduledTask -TaskName Alfred -Confirm:$false).
$ErrorActionPreference = 'Stop'
$me = "$env:USERDOMAIN\$env:USERNAME"
$start = Join-Path $PSScriptRoot 'start_alfred.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -WorkingDirectory (Split-Path $PSScriptRoot) `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$start`" -WebChat"

$eventClass = Get-CimClass -ClassName MSFT_TaskEventTrigger -Namespace Root/Microsoft/Windows/TaskScheduler
function On-SystemEvent($provider, $id) {
    $t = New-CimInstance -CimClass $eventClass -ClientOnly
    $t.Enabled = $true
    $t.Delay = 'PT20S'  # let Wi-Fi, audio and the GPU come back first
    $t.Subscription = "<QueryList><Query Id='0' Path='System'><Select Path='System'>" +
        "*[System[Provider[@Name='$provider'] and EventID=$id]]</Select></Query></QueryList>"
    $t
}
$triggers = @(
    (New-ScheduledTaskTrigger -AtLogOn -User $me),
    (On-SystemEvent 'Microsoft-Windows-Power-Troubleshooter' 1),  # resumed from sleep
    (On-SystemEvent 'Microsoft-Windows-Kernel-Power' 507)          # left Modern Standby
)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -Priority 4
# Priority 4 = normal. Task Scheduler's default (7) is below normal, and every Alfred process
# inherits it: Whisper took 82 s to load instead of 21 s, and replies slowed under any load.
$principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName 'Alfred' -Action $action -Trigger $triggers -Settings $settings `
    -Principal $principal -Description "Starts Alfred ($(Split-Path $PSScriptRoot)) at login and after sleep." -Force | Out-Null
Write-Host "Scheduled task 'Alfred' installed: starts at login and after sleep."
