# Starts Alfred: Ollama check -> event bus -> Alfred server -> model preload -> (optional) web chat.
#   powershell -ExecutionPolicy Bypass -File scripts\start_alfred.ps1 [-WebChat] [-NoVoice] [-NoHud]
# stop_alfred.ps1 stops exactly what this started (PIDs saved in the vault).
param([switch]$WebChat, [switch]$NoVoice, [switch]$NoHud)
$ErrorActionPreference = 'Stop'

$root  = Split-Path -Parent $PSScriptRoot
$vault = if ($env:OPENJARVIS_HOME) { $env:OPENJARVIS_HOME } else { Join-Path $env:USERPROFILE '.openjarvis' }
$logs  = Join-Path $vault 'logs'
$pidFile = Join-Path $vault 'alfred_pids.json'
New-Item -ItemType Directory -Force $logs | Out-Null

if (Test-Path $pidFile) {
    # A crash, reboot or killed parent leaves the file behind; only refuse if one of its processes still runs.
    $alive = (Get-Content $pidFile -Raw | ConvertFrom-Json).PSObject.Properties.Value | Where-Object { Get-Process -Id $_ -ErrorAction SilentlyContinue }
    if ($alive) { throw "Alfred already looks started ($pidFile exists). Run stop_alfred.ps1 first." }
    Remove-Item $pidFile
}

# uv and Ollama live on the user PATH; the project Python lives outside AppData (see PRD 0).
$env:Path = [Environment]::GetEnvironmentVariable('Path','User') + ';' + $env:Path
# Web search and free cloud-help keys the user set (a shell opened before setting them wouldn't have them).
foreach ($k in 'YOUDOTCOM_API_KEY', 'TAVILY_API_KEY', 'GEMINI_API_KEY', 'GROQ_API_KEY', 'OPENROUTER_API_KEY') {
    $v = [Environment]::GetEnvironmentVariable($k, 'User')
    if ($v) { Set-Item "env:$k" $v }
}
# You.com first; core/tools/read_page.py backs it up with Tavily, then DuckDuckGo.
if ($env:YOUDOTCOM_API_KEY) { $env:OPENJARVIS_WEB_SEARCH_ENGINE = 'youcom' }
if (-not $env:UV_PYTHON_INSTALL_DIR) { $env:UV_PYTHON_INSTALL_DIR = Join-Path (Split-Path -Parent $root) '.uv-python' }
# Context window OpenJarvis requests from Ollama (inherited by the server; also used by the warm-up).
if (-not $env:JARVIS_NUM_CTX) { $env:JARVIS_NUM_CTX = '16384' }

function Wait-Url($url, $seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        try { Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 2 | Out-Null; return $true } catch { Start-Sleep 1 }
    }
    return $false
}

# 1. Ollama: must be up, local-only, cloud off.
if (-not (Wait-Url 'http://127.0.0.1:11434/api/version' 2)) {
    Start-Process explorer.exe -ArgumentList ('"' + "$env:LOCALAPPDATA\Programs\Ollama\ollama app.exe" + '"')
    if (-not (Wait-Url 'http://127.0.0.1:11434/api/version' 40)) { throw 'Ollama did not start.' }
}
if ([Environment]::GetEnvironmentVariable('OLLAMA_NO_CLOUD','User') -ne '1') {
    throw 'OLLAMA_NO_CLOUD is not set to 1: Ollama cloud models could send prompts off this PC.'
}

$started = [ordered]@{}
function Start-Part($name, $file, $argList, $dir) {
    # Keep the last run's errors: a restart used to wipe the log of the bug being chased.
    $err = Join-Path $logs "$name.err.log"
    if (Test-Path $err) { Move-Item $err (Join-Path $logs "$name.prev.err.log") -Force }
    $p = Start-Process -FilePath $file -ArgumentList $argList -WorkingDirectory $dir -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logs "$name.out.log") -RedirectStandardError (Join-Path $logs "$name.err.log")
    $started[$name] = $p.Id
    # Saved after every part so stop_alfred.ps1 can clean up even if a later step fails.
    $started | ConvertTo-Json | Set-Content -Encoding ascii $pidFile
}

# The project's Python directly: `uv run` added a uv.exe per part (~24 MB each) and ~0.3 s each.
# Dependencies are installed by setup (uv sync) and checked by the tests.
$py = Join-Path $root '.venv\Scripts\python.exe'
# numpy/SciPy's OpenBLAS reserves ~1.5 GB per process for its thread pool; Alfred never needs it.
# Set for Alfred's own processes only (inherited), nothing system-wide.
$env:OPENBLAS_NUM_THREADS = '1'
# A restart is always normal mode (voice_daemon/performance.py).
Remove-Item -ErrorAction SilentlyContinue (Join-Path $vault 'performance_mode')
# 2. Event bus, server, voice and HUD all start together (boot ~38 s -> ~25 s, 2026-12-20): none
# needs the server to load. The voice only calls it when asked something (server is up at ~12 s,
# the voice at ~22 s); the HUD waits up to 30 s for it. The voice says "All systems running" when
# it is listening, timed to the HUD's boot animation.
Start-Part 'bus'    $py '-m shared.bus' $root
Start-Part 'server' $py '-m core.server' $root
if (-not $NoVoice) { Start-Part 'voice' $py '-m voice_daemon.daemon' $root }
# HUD wallpaper: lives and dies with Alfred (its Edge window is in a kill-on-close job object).
if (-not $NoHud) { Start-Part 'hud' $py '-m hud.service' $root }

# Warm the default model straight from Ollama (no server needed), alongside Whisper loading
# (the brain still loads 100% on the GPU with Whisper there, measured). so the first reply is fast. The warm-up must use the same num_ctx as
#    OpenJarvis's requests: a different context size makes Ollama reload the model (~18 s).
$model = (Select-String -Path (Join-Path $root 'core\config\openjarvis.toml') -Pattern '^default_model\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
$sw = [Diagnostics.Stopwatch]::StartNew()
$warm = @{ model = $model; stream = $false; messages = @(@{ role = 'user'; content = 'hi' }); options = @{ num_predict = 1; num_ctx = [int]$env:JARVIS_NUM_CTX } }
Invoke-RestMethod 'http://127.0.0.1:11434/api/chat' -Method Post -ContentType 'application/json' `
    -Body ($warm | ConvertTo-Json -Depth 4) -TimeoutSec 300 | Out-Null
Write-Host ("model {0} loaded in {1:N1}s" -f $model, $sw.Elapsed.TotalSeconds)
if (-not (Wait-Url 'http://127.0.0.1:8000/health' 90)) { throw "Alfred server did not come up; see $logs\server.err.log" }

# 6. Optional: OpenJarvis web chat (approval buttons live here until the Phase 4 HUD).
if ($WebChat) {
    $front = Join-Path (Split-Path -Parent $root) 'OpenJarvis\frontend'
    # Vite directly from the installed packages: no npm/npx registry lookup, so it starts offline.
    Start-Part 'webchat' (Get-Command node.exe).Source 'node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort' $front
    if (Wait-Url 'http://127.0.0.1:5173' 60) { Write-Host 'web chat: http://127.0.0.1:5173' }
}

Write-Host 'Alfred is running: http://127.0.0.1:8000'
