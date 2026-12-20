# Removes everything Alfred has added to this PC. This file is also the install ledger:
# every phase that adds something to the system adds its removal here.
#
#   powershell -ExecutionPolicy Bypass -File <Alfred folder>\alfred-root\scripts\uninstall_alfred.ps1           # dry run: lists only
#   powershell -ExecutionPolicy Bypass -File <Alfred folder>\alfred-root\scripts\uninstall_alfred.ps1 -Remove   # actually removes
#
# Options:  -KeepOllama  keep the Ollama app, its models and settings (if you use it elsewhere)
#           -KeepUv      keep the uv tool and its cache
#           -DeleteMyFiles  also delete AlfredWorkspace when they contain files
#                           (without it they are removed only if empty)
#
# Ledger (what was added, by phase):
#   Phase 0  uv (winget astral-sh.uv) + user PATH entry; uv cache (AppData\Local\uv, Roaming\uv)
#            <Alfred folder>\.uv-python (project Python 3.12); <Alfred folder>\alfred-root
#            %USERPROFILE%\.openjarvis (vault); %USERPROFILE%\AlfredWorkspace
#            <Alfred folder>\OpenJarvis (clone + .venv + frontend node_modules); npx npm@11.21.3 cache
#   Phase 1  Ollama (winget Ollama.Ollama) + PATH entry + Startup shortcut; ~\.ollama models;
#            user env vars OLLAMA_NO_CLOUD, OLLAMA_KEEP_ALIVE; <Alfred folder>\alfred_prd_v3.md
#            Google: read-only Calendar + Gmail grant, write to its own "Alfred" calendar only; + "Alfred" Cloud project (manual, see end)
#   Phase 2  Whisper models in ~\.cache\huggingface\hub; NVIDIA cuBLAS/cuDNN (inside .venv
#            and the uv cache only); CUDA compile cache entries (AppData\Roaming\NVIDIA\ComputeCache);
#            custom wake-word models in the vault (vault\wakewords)
#            <Alfred folder>\wakeword-train (local wake-word trainer: repos, its own .venv with CUDA
#            PyTorch, ~4 GB of training data); its downloads also sit in the uv cache
#   Phase 3  Scheduled task "Alfred" (start at login / after sleep); <Alfred folder>\alfred_backlog.md;
#            HUD wallpaper: its Edge profile in the vault (vault\hud\edge-profile), removed with the vault
#            File search index (vault\file_index.db, file_index.toml), removed with the vault
#            Revision cards (FR-5): fsrs (inside .venv), vault\fsrs_tutor.db, vault\hud\whiteboard.json, removed with the vault
#            Saved PDFs in ~\AlfredWorkspace\Documents (your files, see -DeleteMyFiles)
#            Voice ID: sherpa-onnx (inside .venv) and the speaker model + your voice print
#            (vault\models\speaker), removed with the vault
#            pywin32 (inside .venv)
#            Gestures and face ID: mediapipe + opencv (inside .venv); gesture and face models and your
#            face prints (vault\models\gesture, vault\models\face), removed with the vault
#            <Alfred folder>\voice-train (voice cloning + Piper training: its own .venv with CUDA PyTorch,
#            Chatterbox model, generated clips); its downloads also sit in the uv/Hugging Face caches
param([switch]$Remove, [switch]$KeepOllama, [switch]$KeepUv, [switch]$DeleteMyFiles,
      [string]$Base = (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent))  # the folder holding alfred-root
$ErrorActionPreference = 'Continue'
# This file lives inside a folder it deletes: run a copy from TEMP, outside every folder it removes.
if ($Remove -and $PSCommandPath -like "$Base\*") {
    $copy = Join-Path $env:TEMP 'uninstall_alfred.ps1'
    Copy-Item -LiteralPath $PSCommandPath $copy -Force
    $fwd = @('-Remove', '-Base', $Base) + $(if ($KeepOllama) { '-KeepOllama' }) + $(if ($KeepUv) { '-KeepUv' }) + $(if ($DeleteMyFiles) { '-DeleteMyFiles' })
    Set-Location $env:TEMP
    & powershell -NoProfile -ExecutionPolicy Bypass -File $copy @fwd
    exit $LASTEXITCODE
}
$U = $env:USERPROFILE; $L = $env:LOCALAPPDATA; $R = $env:APPDATA
$mode = if ($Remove) { 'REMOVING' } else { 'DRY RUN (nothing is changed; add -Remove to delete)' }
Write-Host "Alfred uninstaller - $mode`n"

function Drop($path, $why) {
    if (-not (Test-Path -LiteralPath $path)) { return }
    $gb = (Get-ChildItem -LiteralPath $path -Recurse -Force -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum / 1GB
    Write-Host ("  {0,7:N2} GB  {1}  ({2})" -f $gb, $path, $why)
    if ($Remove) {
        Remove-Item -LiteralPath $path -Recurse -Force -ErrorAction SilentlyContinue
        if (Test-Path -LiteralPath $path) { Write-Warning "could not fully remove $path (in use?)" }
    }
}
function DropEnv($name) {
    $v = [Environment]::GetEnvironmentVariable($name, 'User')
    if ($null -eq $v) { return }
    Write-Host "  env var    $name=$(if ($name -like '*KEY*') { '(hidden)' } else { $v })"
    if ($Remove) { [Environment]::SetEnvironmentVariable($name, $null, 'User') }
}
function DropPathEntry($match) {
    $parts = [Environment]::GetEnvironmentVariable('Path', 'User') -split ';'
    $hit = $parts | Where-Object { $_ -like $match }
    foreach ($h in $hit) { Write-Host "  PATH entry $h" }
    if ($Remove -and $hit) {
        [Environment]::SetEnvironmentVariable('Path', (($parts | Where-Object { $_ -notlike $match -and $_ }) -join ';'), 'User')
    }
}
function DropIfEmptyOr($path) {
    if (-not (Test-Path -LiteralPath $path)) { return }
    $files = @(Get-ChildItem -LiteralPath $path -Recurse -Force -File -ErrorAction SilentlyContinue)
    if ($files.Count -eq 0 -or $DeleteMyFiles) { Drop $path 'work folder' }
    else { Write-Host "  kept       $path ($($files.Count) of your files; use -DeleteMyFiles to remove)" }
}

# 1. Stop Alfred and Ollama so nothing holds files open.
Write-Host '[processes]'
if (Get-ScheduledTask -TaskName 'Alfred' -ErrorAction SilentlyContinue) {
    Write-Host '  scheduled task Alfred (start at login / after sleep)'
    if ($Remove) { Unregister-ScheduledTask -TaskName 'Alfred' -Confirm:$false }
}
$stop = "$Base\alfred-root\scripts\stop_alfred.ps1"
if (Test-Path "$U\.openjarvis\alfred_pids.json") {
    Write-Host '  stop Alfred (stop_alfred.ps1)'
    if ($Remove) { & powershell -NoProfile -ExecutionPolicy Bypass -File $stop }
}
if (-not $KeepOllama) {
    $o = Get-Process -Name 'ollama', 'ollama app' -ErrorAction SilentlyContinue
    if ($o) { Write-Host "  stop Ollama ($($o.Count) processes)"; if ($Remove) { $o | Stop-Process -Force; Start-Sleep 2 } }
}

# 2. Alfred, OpenJarvis and their Python (the NVIDIA libraries live inside the .venv).
Write-Host "`n[Alfred and OpenJarvis]"
Drop "$Base\alfred-root" 'Alfred code + .venv incl. NVIDIA cuBLAS/cuDNN, HUD three.js (hud\web\vendor)'
Drop "$Base\OpenJarvis" 'OpenJarvis clone + .venv + web-chat packages'
Drop "$Base\voice-train" 'voice cloning + Piper training: PyTorch, models, clips'
Drop "$Base\wakeword-train" 'wake-word trainer: PyTorch, training data, generated clips'
Drop "$Base\.uv-python" 'project Python 3.12'
Drop "$Base\train" 'model retraining: PyTorch, Unsloth, Gemma 4 weights (hf), datasets, adapters'
Drop "$Base\alfred_backlog.md" 'backlog of ideas written by Claude'
Drop "$Base\alfred_prd_v3.md" 'PRD v3 written by Claude (your original PRD is kept)'
Drop "$U\.openjarvis" 'vault: config, memory, audit, Google token, voices, logs'
DropIfEmptyOr "$U\AlfredWorkspace"

# 3. Downloaded speech models and caches.
Write-Host "`n[models and caches]"
$hub = "$U\.cache\huggingface\hub"
foreach ($m in 'models--mobiuslabsgmbh--faster-whisper-large-v3-turbo', 'models--Systran--faster-whisper-base') {
    Drop "$hub\$m" 'Whisper speech model'
    Drop "$hub\.locks\$m" 'download lock files'
}
foreach ($d in "$hub\.locks", $hub, "$U\.cache\huggingface") {  # only if nothing else is left in them
    if ((Test-Path $d) -and -not (Get-ChildItem $d -Force -ErrorAction SilentlyContinue)) { Drop $d 'now empty' }
}
Get-ChildItem "$L\npm-cache\_npx" -Directory -ErrorAction SilentlyContinue | ForEach-Object {
    $pkg = "$($_.FullName)\node_modules\npm\package.json"
    if ((Test-Path $pkg) -and (Get-Content $pkg -Raw | ConvertFrom-Json).version -eq '11.21.3') { Drop $_.FullName 'npx copy of npm 11.21.3' }
}
Drop "$R\NVIDIA\ComputeCache" 'CUDA compile cache (shared by CUDA apps; they rebuild it automatically)'

# 4. Ollama: app, models, logs, startup entry, settings.
if (-not $KeepOllama) {
    Write-Host "`n[Ollama]"
    if (winget list --id Ollama.Ollama --exact --accept-source-agreements 2>$null | Select-String 'Ollama.Ollama') {
        Write-Host '  winget uninstall Ollama.Ollama'
        if ($Remove) { winget uninstall --id Ollama.Ollama --exact --silent --accept-source-agreements | Out-Null }
    }
    Drop "$L\Programs\Ollama" 'Ollama program (left over after uninstall)'
    Drop "$U\.ollama" 'Ollama models (gemma4, qwen3.5) and keys'
    Drop "$L\Ollama" 'Ollama logs and settings'
    Drop "$R\Microsoft\Windows\Start Menu\Programs\Startup\Ollama.lnk" 'starts Ollama at login'
    DropEnv 'OLLAMA_NO_CLOUD'; DropEnv 'OLLAMA_KEEP_ALIVE'
    DropPathEntry "$L\Programs\Ollama*"
}
# Web search keys (FR-search, set by the user if they made a free account)
DropEnv 'YOUDOTCOM_API_KEY'; DropEnv 'TAVILY_API_KEY'
# Free cloud-help keys (FR-7b), if the user set them
DropEnv 'GEMINI_API_KEY'; DropEnv 'GROQ_API_KEY'; DropEnv 'OPENROUTER_API_KEY'

# 5. uv: tool, cache, PATH entry.
if (-not $KeepUv) {
    Write-Host "`n[uv]"
    Drop "$L\uv" 'uv download cache (holds copies of every package, incl. NVIDIA)'
    Drop "$R\uv" 'uv data'
    if (winget list --id astral-sh.uv --exact 2>$null | Select-String 'astral-sh.uv') {
        Write-Host '  winget uninstall astral-sh.uv'
        if ($Remove) { winget uninstall --id astral-sh.uv --exact --silent | Out-Null }
    }
    DropPathEntry '*\WinGet\Packages\astral-sh.uv_*'
}

# 6. <Alfred folder> itself if nothing but your own PRD remains.
$left = @(Get-ChildItem "$Base" -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -ne 'alfred_master_product_requirements_document.md' })
if ($Remove -and $left.Count -eq 0) { Write-Host "`n<Alfred folder> now holds only your original PRD." }

Write-Host @"

[outside this PC - do these by hand]
  - Remove Alfred's calendar and Gmail access: https://myaccount.google.com/permissions
  - Delete the "Alfred" calendar: Google Calendar > Settings > Alfred > Remove calendar > Delete
  - Delete the 'Alfred' project:     https://console.cloud.google.com/ (IAM & Admin > Settings > Shut down)
  - If you signed in to the Ollama app with an account, that account stays at ollama.com.
"@
if (-not $Remove) { Write-Host 'Dry run only. Re-run with -Remove to delete the items above.' }
