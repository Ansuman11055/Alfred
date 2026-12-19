# Creates the Alfred vault (shared with OpenJarvis) and the default trust policy.
# Safe to re-run: never overwrites an existing file. Works in Windows PowerShell 5.1 and PS 7.
$ErrorActionPreference = 'Stop'

$vault = if ($env:OPENJARVIS_HOME) { $env:OPENJARVIS_HOME } else { Join-Path $env:USERPROFILE '.openjarvis' }

foreach ($d in @($vault, "$vault\voices", "$vault\models", "$vault\library\civil_codes",
                 "$env:USERPROFILE\AlfredWorkspace", "$env:USERPROFILE\CAD_Projects")) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}

$permissions = @'
[general]
active_level = "L1"
default_deny = true
hitl_timeout_sec = 45

[hard_denylist]
blocked_globs = ["**/.env*", "**/*.pem", "**/*.key", "**/id_rsa*", "**/*credentials*",
                 "**/.ssh/**", "**/google_token.json", "**/google_client.json", "**/bus.token"]
blocked_dirs  = ["C:/Windows", "C:/Program Files", "C:/Program Files (x86)", "C:/ProgramData"]
# No tool at any level may write these; trust changes go through the gateway only.
write_protected = ["~/.openjarvis/permissions.toml", "~/.openjarvis/audit.db", "~/.openjarvis/models/**"]

[profiles.L0]
description = "Safe Chat & Tutor"
allowed_dirs = []
allow_web_search = true
allow_cad_mcp = false
allow_app_launch = false

[profiles.L1]
description = "Engineering Sandbox (Default)"
allowed_dirs = ["~/AlfredWorkspace", "~/CAD_Projects"]
allow_web_search = true
allow_cad_mcp = true
require_confirm_on_write = true
allow_app_launch = true
allowed_apps = ["acad.exe", "StaadPro.exe", "brave.exe", "chrome.exe", "Code.exe"]  # first launch of each app per session asks

[profiles.L2]
description = "Controlled Desktop Helper"
allowed_dirs = ["~/AlfredWorkspace", "~/CAD_Projects", "~/Documents"]
allow_web_search = true
allow_cad_mcp = true
allow_app_launch = true
allowed_apps = ["acad.exe", "StaadPro.exe", "brave.exe", "chrome.exe", "Code.exe"]

[profiles.L3]
description = "Temporary Elevated (auto-reverts to L1 after ttl_sec)"
ttl_sec = 900
allowed_dirs = ["~/AlfredWorkspace", "~/CAD_Projects", "~/Documents", "~/Downloads"]
allow_web_search = true
allow_cad_mcp = true
allow_app_launch = true
allowed_apps = ["acad.exe", "StaadPro.exe", "brave.exe", "chrome.exe", "Code.exe"]
require_confirm_every_call = true
'@

$permPath = Join-Path $vault 'permissions.toml'
if (-not (Test-Path $permPath)) {
    # UTF-8 without BOM: Python's tomllib rejects a BOM.
    [IO.File]::WriteAllText($permPath, $permissions, (New-Object Text.UTF8Encoding $false))
    Write-Host "created $permPath"
} else {
    Write-Host "kept existing $permPath"
}

Write-Host "vault ready at $vault"
