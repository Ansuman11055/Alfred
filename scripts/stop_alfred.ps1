# Stops exactly the processes start_alfred.ps1 started (and their children). Leaves Ollama running.
$vault = if ($env:OPENJARVIS_HOME) { $env:OPENJARVIS_HOME } else { Join-Path $env:USERPROFILE '.openjarvis' }
$pidFile = Join-Path $vault 'alfred_pids.json'
if (-not (Test-Path $pidFile)) { Write-Host 'Alfred is not running (no PID file).'; exit 0 }

$parts = Get-Content $pidFile -Raw | ConvertFrom-Json
foreach ($p in $parts.PSObject.Properties) {
    # /T takes the child processes too (uv -> python, npx -> npm -> node).
    & taskkill.exe /PID $p.Value /T /F 2>$null | Out-Null
    Write-Host "stopped $($p.Name) (pid $($p.Value))"
}
Remove-Item $pidFile
# The HUD drew the wallpaper: repaint the normal one (SPI_GETDESKWALLPAPER, then SET with notify).
Add-Type -Namespace Alfred -Name Desk -MemberDefinition '[DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern bool SystemParametersInfo(int a, int b, System.Text.StringBuilder c, int d);'
$wp = New-Object System.Text.StringBuilder 260
[Alfred.Desk]::SystemParametersInfo(0x0073, 260, $wp, 0) | Out-Null
[Alfred.Desk]::SystemParametersInfo(0x0014, 0, $wp, 2) | Out-Null
