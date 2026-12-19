# Master Product Requirements Document (PRD): Project ALFRED

**Document Version:** 2.0 (Comprehensive Engineering Specification)  
**Target Assistant Name:** Alfred  
**Core Framework:** Stanford OpenJarvis (`open-jarvis/OpenJarvis`, Apache-2.0)  
**Primary Developer / Code Generator:** Claude (executing sequentially across Phases 0–5)  

---

## 1. Executive Summary & Architectural Vision

### 1.1 Product Goal
Build **Alfred**, a modular, local-first, lifelong personal AI assistant running on **Native Windows 11**. Alfred combines the composed, dry-witted British butler persona of J.A.R.V.I.S. with hands-free acoustic activation (`"Alfred, Wake up"` or a double-clap), sub-second bilingual voice conversation (English, Hindi, Hinglish, and extensible languages), on-demand computer-vision gesture control, automated civil engineering CAD/structural workflows (AutoCAD, STAAD.Pro, and a pluggable registry for future engineering software), Socratic tutoring with spaced repetition, real-time world news awareness, a deterministic kill switch (`"Shut down, Alfred"`), and a futuristic tactical HUD (**ALFRED OS**).

### 1.2 Architectural Paradigm
Stanford's **OpenJarvis** serves as the central intelligence router, agent runtime, hybrid RAG memory store, security guardrail host, and cron scheduler. All peripheral subsystems—always-on acoustic triggers, real-time duplex speech I/O, on-demand webcam gesture tracking, CAD/BIM kernels, and the 3D desktop HUD—run as **decoupled local microservices** communicating over typed JSON/WebSocket IPC, local WebRTC, OpenAI-compatible HTTP (`http://127.0.0.1:8000/v1`), and the Model Context Protocol (MCP).

### 1.3 Longevity & Swappability Principles
1. **Zero Vendor Lock-In:** Every subsystem relies on open standards (MCP, OpenAI-compatible REST/SSE, WebSockets, SQLite, ONNX/GGUF) so future LLMs, TTS models, or CAD engines can be swapped via config without rewriting neighboring services.
2. **Portable Personal Vault:** All persistent state—long-term memory (`memory.db`), security audit logs (`audit.db`), spaced-repetition decks (`fsrs_tutor.db`), dynamic trust policies (`permissions.toml`), CAD macros, and permanent voice reference clips—resides inside a single user directory (`%USERPROFILE%\.openjarvis\`).
3. **Hybrid Resilience:** Critical core reasoning, triggers, security gates, and local fallback TTS run 100% offline, while optional APIs (such as ElevenLabs streaming TTS or cloud LLM escalation for massive multi-part CAD assemblies) degrade gracefully to local engines whenever offline.

---

## 2. Locked Hardware, OS & Resource Budget

### 2.1 Target Host Specifications
* **Device Name:** `<your PC>`
* **Operating System:** Native Windows 11 (x64, PowerShell 7 / Windows Terminal)
* **CPU:** AMD Ryzen 9 8940HX with Radeon Graphics (2.40 GHz base, 16 cores / 32 threads)
* **System RAM:** 16.0 GB installed (15.2 GB usable)
* **Primary Discrete GPU:** NVIDIA GeForce RTX 5050 Laptop GPU (**8 GB VRAM**)
* **Integrated GPU:** AMD Radeon 610M (486 MB)
* **Storage:** ~402 GB free space (552 GB of 954 GB used)
* **Input Hardware:** Standard microphone, webcam (on-demand), keyboard/mouse (no pen/touch display)

### 2.2 Strict 8 GB VRAM & 16 GB RAM Allocation Strategy
Because AutoCAD and STAAD.Pro consume significant GPU and system memory when open alongside Alfred, services MUST obey the following hardware partitioning:

| Subsystem | Target Compute Device | Peak Memory Budget | Model / Engine Choice |
| :--- | :--- | :--- | :--- |
| **Primary Local LLM** | **RTX 5050 GPU** | **~4.8 – 5.8 GB VRAM** (weights + KV cache) | `Gemma 4 E4B` (Q4_0) or `Qwen3.5-9B` (Q4_K_M) via Ollama |
| **Primary TTS (Online)** | Cloud API Stream | **0 MB VRAM** | **ElevenLabs WebSocket Streaming API** |
| **Fallback TTS (Offline)** | **Ryzen 9 CPU** (default) / GPU (optional) | **~65 MB RAM** (CPU) or ~2.4 GB VRAM (GPU) | **Piper (`piper1-gpl`)** on CPU (0 VRAM); optional **ZONOS3-Mini** (ggml) |
| **Speech-to-Text (STT)** | **Ryzen 9 CPU** / shared GPU | **~1.2 – 1.8 GB RAM/VRAM** | `faster-whisper` (`whisper-large-v3-turbo` INT8) + **IndicConformer 600M** (CPU via VEXYL-STT) |
| **Always-On Triggers** | **Ryzen 9 CPU** | **< 150 MB RAM** | `openWakeWord` (ONNX) + `scipy` DSP + MediaPipe `yamnet.tflite` |
| **VAD & Turn Detection** | **Ryzen 9 CPU** | **< 120 MB RAM** | `SileroVADAnalyzer` + `LocalSmartTurnAnalyzerV3` (ONNX) |
| **Gesture Vision (On-Demand)** | **Ryzen 9 CPU** | **< 250 MB RAM** (0 MB when off) | MediaPipe Tasks Vision (`GestureRecognizer` + `HandLandmarker`) |
| **Headroom for AutoCAD / STAAD.Pro + HUD** | Shared GPU & RAM | **~2.0 GB VRAM + ~7.0 GB RAM** | Tauri v2 WebView2 HUD + active CAD/structural viewport |

### 2.3 Non-Negotiable Windows Runtime Rules
1. **Python Version Lock:** All Python virtual environments MUST use **Python 3.11 or 3.12** managed via `uv` and locked `uv.lock` manifests. Python 3.14+ MUST NOT be used because OpenJarvis core scientific dependencies lack Windows wheels.
2. **Windows Session Isolation Rule:** `voice_daemon` (microphone capture) and `hud_app` (transparent overlay + system tray) MUST run inside the logged-in interactive Windows desktop session (via Windows Task Scheduler configured with *"Run only when user is logged on"*). They MUST NEVER be installed as Session 0 Windows Services (`LocalSystem`), which block audio endpoints and tray/UI rendering.
3. **Native Windows Priority:** Run OpenJarvis, Pipecat, MediaPipe, AutoCAD COM, and STAAD.Pro OpenSTAAD natively on Windows 11 without requiring WSL2 or Docker for daily operation. (Docker/Podman remains optional for isolated `SandboxedAgent` code execution when installed).

---

## 3. Monorepo Architecture & Service Topology

### 3.1 Repository Layout (`/alfred-root`)
```text
alfred-root/
├── ALFRED_PRD.md                 # This master specification
├── pyproject.toml                # Root uv workspace config (requires-python = ">=3.11,<3.13")
├── uv.lock                       # Deterministic dependency lockfile
├── .env.example                  # API keys & runtime toggles (never commit .env)
├── .gitignore                    # Excludes .env, *.db, *.wav, build artifacts, secrets
│
├── shared/                       # Shared IPC contracts & utilities
│   ├── schemas/
│   │   ├── events.py             # Pydantic v2 models (VoiceEvent, GestureEvent, HudTelemetry)
│   │   ├── security.py           # PermissionRequest, PermissionDecision, TrustLevel (L0-L3)
│   │   ├── cad.py                # CadAdapterManifest, CadCommand, CadArtifactResult
│   │   ├── tutor.py              # TutorCard, ReviewLog, WhiteboardPayload
│   │   └── types.ts              # Generated/mirrored TypeScript interfaces for hud_app
│   └── bus.py                    # Local WebSocket pub/sub event router (127.0.0.1:8765)
│
├── core/                         # OpenJarvis Brain, Security Gateway, Tutor & Persona
│   ├── config/
│   │   ├── openjarvis.toml       # Model routing, memory, digest, and MCP server registry
│   │   └── system_prompts.py     # Alfred persona & spoken-text normalization prompts
│   ├── security/
│   │   ├── gateway.py            # Default-Deny Permission Gateway wrapping ToolExecutor
│   │   ├── policy.py             # Live hot-reload parser for ~/.openjarvis/permissions.toml
│   │   └── audit.py              # SQLite AuditLogger wrapper + HITL confirm_callback bridge
│   ├── tutor/
│   │   ├── agent.py              # Custom TutorAgent (Socratic + Feynman + RAG retrieval)
│   │   └── fsrs_store.py         # SQLite FSRS v5 spaced-repetition scheduler
│   └── digest/
│       └── morning_brief.py      # Scheduled world news, weather, schedule & FSRS review brief
│
├── voice_daemon/                 # Always-On Triggers, Kill Switch & Pipecat Duplex Pipeline
│   ├── audio_ring.py             # Thread-safe 16 kHz mono ring buffer (sounddevice / PyAudio)
│   ├── wake_detector.py          # openWakeWord ONNX ("Alfred, Wake up" + "Shut down, Alfred")
│   ├── clap_detector.py          # Stage 1 scipy bandpass + Stage 2 MediaPipe yamnet.tflite
│   ├── kill_switch.py            # Pre-LLM deterministic termination + Ctrl+Alt+Shift+K hook
│   ├── pipeline.py               # Pipecat streaming pipeline (Silero VAD + Smart Turn v3.2)
│   ├── stt_router.py             # English/Hindi/Hinglish STT router
│   └── tts_router.py             # Hybrid ElevenLabs streaming + Piper/ZONOS3-Mini fallback
│
├── vision_daemon/                # On-Demand Webcam Gesture Controller
│   ├── server.py                 # WebSocket daemon (127.0.0.1:8766), camera off by default
│   ├── recognizer.py             # MediaPipe GestureRecognizer + HandLandmarker (LIVE_STREAM)
│   └── math_utils.py             # Pinch zoom delta, 3D wrist orbit angles, 300ms debounce
│
├── mcp_servers/                  # Pluggable Civil Engineering CAD/BIM & Web Search MCPs
│   ├── cad_registry.json         # Hot-pluggable registry for current & future CAD tools
│   ├── autocad_mcp/
│   │   ├── server.py             # Unified AutoCAD MCP (headless ezdxf + live win32com bridge)
│   │   └── validator.py          # Layer, entity count, bounding-box & DXF audit checker
│   ├── staad_mcp/
│   │   ├── server.py             # STAAD.Pro OpenSTAAD COM MCP (geometry, loads, run, results)
│   │   └── checks.py             # Displacement, support reaction & member force extractor
│   ├── future_adapters/
│   │   ├── build123d_stub.py     # Pre-wired slot for build123d-mcp (STEP/STL/B-rep)
│   │   ├── freecad_stub.py       # Pre-wired slot for freecad-mcp + Reinforcement/BBS
│   │   └── ifc_stub.py           # Pre-wired slot for IfcOpenShell / IfcMCP (IFC4/4.3)
│   └── web_search_mcp/
│       └── server.py             # Local multi-engine web search + clean Markdown page extractor
│
├── hud_app/                      # Tauri v2 (Rust + React/TypeScript + Three.js/R3F)
│   ├── src-tauri/
│   │   ├── tauri.conf.json       # Transparent, frameless, always-on-top window configuration
│   │   └── src/
│   │       ├── main.rs           # System tray, global kill hotkey, child process lifecycle
│   │       └── hit_test.rs       # Cursor-position click-through forwarding for Ambient Orb
│   └── src/
│       ├── App.tsx               # Mode A (Ambient Orb) <-> Mode B (ALFRED OS Deck) switcher
│       ├── theme/palettes.ts     # CYAN, BLUE, EMBER, ICE live CSS variable themes
│       ├── components/
│       │   ├── TopNavBar.tsx     # ALFRED OS status, tabs, Palette Switcher, live clock
│       │   ├── ArcReactorOrb.tsx # Three.js/R3F concentric radial ring + audio FFT shader
│       │   ├── LeftTelemetry.tsx # VRAM/RAM/API Limits, Today/Schedule, System Pulse graph
│       │   ├── ApprovalQueue.tsx # "WAITING ON YOU" HITL DENY/APPROVE interactive cards
│       │   ├── RightPanel.tsx    # Telemetry/Spend, Agent Roster, live Activity stream
│       │   ├── CadViewport.tsx   # Three.js / web-ifc / occt-import-js / SVG-DXF 3D viewer
│       │   └── TutorBoard.tsx    # KaTeX math + Mermaid diagram + FSRS flashcard deck
│       └── hooks/useAlfredBus.ts # Reconnecting WebSocket client to shared/bus.py
│
├── scripts/                      # Setup, Benchmarking & Windows Autostart
│   ├── init_vault.ps1            # Creates %USERPROFILE%\.openjarvis\ structure & defaults
│   ├── install_autostart.ps1     # Registers interactive Windows Task Scheduler login task
│   ├── uninstall_autostart.ps1   # Cleanly removes login task
│   └── verify_phase*.py          # Automated verification gate scripts (Phases 0–5)
│
└── tests/                        # Unit and integration tests per module
```

### 3.2 User Vault Layout (`%USERPROFILE%\.openjarvis\`)
```text
%USERPROFILE%\.openjarvis\
├── config.toml                   # OpenJarvis main runtime configuration
├── permissions.toml              # Hot-reloaded L0–L3 trust policy & allowed_dirs
├── memory.db                     # OpenJarvis hybrid RAG SQLite + vector store
├── audit.db                      # Immutable security audit log of all tool invocations
├── fsrs_tutor.db                 # Spaced-repetition cards, review logs & mastery metrics
├── voices/
│   └── alfred_ref.wav            # Saved 20–60s dry studio reference clip for lifelong cloning
└── library/
    └── civil_codes/              # User-indexed PDFs (IS 456, IS 800, IS 1893, notes)
```

### 3.3 Local Port & IPC Topology
All local services bind exclusively to `127.0.0.1` (loopback only, never `0.0.0.0`):
* `127.0.0.1:8000` — OpenJarvis OpenAI-compatible HTTP/SSE server (`/v1/chat/completions`, `/v1/models`, `/health`)
* `127.0.0.1:8765` — Central Event Bus & HUD Telemetry WebSocket (`shared/bus.py`)
* `127.0.0.1:8766` — On-Demand Vision Gesture WebSocket (`vision_daemon/server.py`)
* `127.0.0.1:8767` — Pipecat Local WebRTC Signaling / Audio Stream Endpoint (`voice_daemon/pipeline.py`)

---

## 4. Canonical IPC Data Contracts

Claude MUST implement these exact schemas in `shared/schemas/` (Pydantic v2) and mirror them in `shared/schemas/types.ts` so Python services and the Tauri TypeScript HUD share strict compile-time contracts.

```python
# shared/schemas/events.py
from enum import Enum
from typing import Literal, Optional, Dict, Any, List
from pydantic import BaseModel, Field
from datetime import datetime

class AssistantState(str, Enum):
    STANDBY = "standby"           # Low-power wake/clap listening only
    LISTENING = "listening"       # Active user speech capture
    THINKING = "thinking"         # LLM reasoning or MCP tool execution
    SPEAKING = "speaking"         # Streaming TTS audio output
    GESTURE_ACTIVE = "gesture"    # Webcam hand-tracking enabled
    SHUTTING_DOWN = "shutdown"    # Deterministic teardown in progress

class VoiceEvent(BaseModel):
    event_type: Literal["wake", "double_clap", "standby", "hard_kill", "vad_start", "vad_stop", "transcript", "audio_level"]
    trigger_source: Optional[str] = None          # e.g., "openwakeword:alfred_wake_up" or "clap_yamnet"
    transcript: Optional[str] = None
    language: Optional[str] = None                # "en", "hi", "hi-en", etc.
    audio_rms: float = Field(default=0.0, ge=0.0, le=1.0)
    latency_ms: Optional[float] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)

class GestureEvent(BaseModel):
    gesture_name: Literal["Open_Palm", "Closed_Fist", "Pointing_Up", "Thumb_Up", "Thumb_Down", "Victory", "Pinch", "None"]
    handedness: Literal["Left", "Right", "Unknown"] = "Unknown"
    confidence: float = Field(ge=0.0, le=1.0)
    wrist_x: float = 0.0                          # Normalized [0.0, 1.0]
    wrist_y: float = 0.0
    pinch_delta: float = 0.0                      # Continuous zoom delta (-1.0 to +1.0)
    orbit_dx: float = 0.0                         # Horizontal 3D rotation delta
    orbit_dy: float = 0.0                         # Vertical 3D rotation delta
    timestamp: datetime = Field(default_factory=datetime.utcnow)

class TrustLevel(str, Enum):
    L0_SAFE_CHAT = "L0"
    L1_ENGINEERING_SANDBOX = "L1"
    L2_CONTROLLED_DESKTOP = "L2"
    L3_TEMPORARY_ADMIN = "L3"

class PermissionRequest(BaseModel):
    request_id: str
    agent_name: str                               # e.g., "AUTOCAD", "STAAD", "FILE_OPS"
    tool_name: str
    action_category: Literal["read", "write", "execute", "delete", "network"]
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    target_resource: str                          # Exact file path, COM command, or URL
    arguments_preview: str
    created_at: datetime = Field(default_factory=datetime.utcnow)

class PermissionDecision(BaseModel):
    request_id: str
    approved: bool
    decided_by: Literal["hud_click", "voice_confirm", "gesture_thumb", "timeout_deny"]
    timestamp: datetime = Field(default_factory=datetime.utcnow)

class AgentStatusItem(BaseModel):
    name: str                                     # e.g., "ALFRED", "AUTOCAD", "STAAD", "TUTOR", "SCOUT", "VISION"
    role: str
    status: Literal["ONLINE", "WORKING", "NEEDS YOU", "STANDBY", "OFFLINE"]
    elapsed_label: str                            # e.g., "2m", "idle"

class HudTelemetry(BaseModel):
    state: AssistantState
    trust_level: TrustLevel
    l3_expires_in_sec: Optional[int] = None
    active_palette: Literal["CYAN", "BLUE", "EMBER", "ICE"] = "CYAN"
    tts_mode: Literal["elevenlabs", "local"] = "elevenlabs"
    active_language: str = "en-hi"
    vram_used_gb: float
    vram_total_gb: float = 8.0
    ram_used_gb: float
    ram_total_gb: float = 15.2
    last_turn_latency_ms: float
    tokens_per_sec: float
    api_spend_today_usd: float = 0.0
    fleet_active_count: int
    fleet_total_count: int
    agents: List[AgentStatusItem]
    pending_approvals: List[PermissionRequest]
    recent_activity: List[Dict[str, str]]         # [{"time": "15:57:10", "agent": "STAAD", "message": "..."}]
```

---

## 5. Detailed Functional Requirements (FR-1 through FR-11)

### FR-1: Always-On Voice & Two-Stage Double-Clap Activation
* **Shared Audio Capture:** `voice_daemon/audio_ring.py` opens a single 16 kHz, 16-bit mono audio input stream into a lock-free ring buffer on the Ryzen 9 CPU.
* **Wake Word Engine (`openWakeWord`):**
  * Runs continuous ONNX inference on 80 ms audio frames for the primary wake model trained on **`"Alfred, Wake up"`**.
  * Configurable confidence threshold (`default = 0.55`) and cooldown (`1.5 s`) to prevent duplicate triggers.
* **Two-Stage Double-Clap Detector (`clap_detector.py`):**
  * **Stage 1 (Fast DSP Transient Gate):** Uses `scipy.signal` 200–3200 Hz Butterworth bandpass filtering and adaptive RMS noise-floor tracking to detect two sharp percussive impulses separated by `120 ms – 550 ms`.
  * **Stage 2 (Neural Audio Verification):** Only when Stage 1 triggers, slices the buffered `0.975 s` audio window and runs **MediaPipe Audio Classifier (`yamnet.tflite`)** on CPU. Activation fires ONLY if AudioSet class `"Clap"` / `"Hands"` scores above `0.45`, rejecting desk knocks, dropped pens, and door slams without wasting idle CPU.
* **Wake Response:** Transitions state from `STANDBY` to `LISTENING`, plays a subtle harmonic chime, expands or illuminates the HUD orb, and opens the Pipecat speech stream.

### FR-2: Dynamic Restricted Computer Access (Default-Deny Permission Gateway)
* **External Enforcement:** Authorization MUST execute outside the LLM by wrapping OpenJarvis's `ToolExecutor` and every external MCP call in `core/security/gateway.py` with `default_deny = True`.
* **Hot-Reloadable Policy File (`%USERPROFILE%\.openjarvis\permissions.toml`):** Watching file modification timestamps allows switching trust levels live from the HUD or by voice without restarting Alfred:

```toml
[general]
active_level = "L1"
default_deny = true
hitl_timeout_sec = 45

[hard_denylist]
# Blocked across ALL levels (L0–L3), enforced via is_sensitive_file() + path regex
blocked_globs = ["**/.env*", "**/*.pem", "**/*.key", "**/id_rsa*", "**/*credentials*", "**/.ssh/**"]
blocked_dirs = ["C:/Windows", "C:/Program Files", "C:/Program Files (x86)"]

[profiles.L0]
description = "Safe Chat & Tutor"
allowed_dirs = []
allow_web_search = true
allow_cad_mcp = false
allow_app_launch = false
allow_host_shell = false

[profiles.L1]
description = "Engineering Sandbox (Default)"
allowed_dirs = ["~/AlfredWorkspace", "~/CAD_Projects"]
allow_web_search = true
allow_cad_mcp = true
require_confirm_on_write = true
allow_app_launch = false
allow_host_shell = false

[profiles.L2]
description = "Controlled Desktop Helper"
allowed_dirs = ["~/AlfredWorkspace", "~/CAD_Projects", "~/Documents"]
allow_web_search = true
allow_cad_mcp = true
allow_app_launch = true
allowed_apps = ["acad.exe", "StaadPro.exe", "FreeCAD.exe"]
allow_host_shell = false

[profiles.L3]
description = "Temporary Admin (Auto-reverts to L1 after ttl_sec)"
ttl_sec = 900
allowed_dirs = ["~/AlfredWorkspace", "~/CAD_Projects", "~/Documents", "~/Downloads"]
allow_web_search = true
allow_cad_mcp = true
allow_app_launch = true
allow_host_shell = true
require_confirm_every_call = true
```

* **Guardrails & Auditing:**
  * Enable OpenJarvis `GuardrailsEngine` with `SecretScanner` and `PIIScanner` set to `REDACT` before any prompt leaves localhost (e.g., to ElevenLabs or optional cloud fallback).
  * Wire OpenJarvis `confirm_callback` directly to `PermissionRequest` events published to the HUD's **"WAITING ON YOU"** queue (`ApprovalQueue.tsx`). Users can approve/deny by clicking `APPROVE`/`DENY`, saying *"Approve"* / *"Deny"*, or flashing `Thumb_Up` / `Thumb_Down` in Gesture Mode.
  * Log every permitted, redacted, and denied call in `%USERPROFILE%\.openjarvis\audit.db` (`id, timestamp, trust_level, agent_name, tool_name, target, decision, decided_by`).

### FR-3: On-Demand Webcam Gesture Control
* **Privacy & Power Rule:** Webcam remains completely uninitialized (`OFF`) during `STANDBY` and normal chat. It activates ONLY when toggled via voice (*"Alfred, enable gesture mode"*), HUD button, or automatically when `CadViewport.tsx` opens.
* **Vision Pipeline (`vision_daemon/`):**
  * Uses **MediaPipe Tasks Vision (`GestureRecognizer` + `HandLandmarker`)** in `LIVE_STREAM` async mode over OpenCV (`640x480 @ 30 FPS` on CPU).
  * Applies a `300 ms` hold-debounce filter on discrete gestures so natural gesticulation while speaking never triggers false actions.
* **Mapped Gesture Controls:**
  * `Open_Palm` (held 300 ms) $\rightarrow$ Immediate voice barge-in / TTS mute.
  * `Thumb_Up` (held 350 ms) $\rightarrow$ Approve top pending item in `WAITING ON YOU` HITL queue.
  * `Thumb_Down` (held 350 ms) $\rightarrow$ Deny top pending item in `WAITING ON YOU` HITL queue.
  * `Victory` (held 400 ms) $\rightarrow$ Toggle HUD between Mode A (Ambient Orb) and Mode B (Command Deck).
  * **Thumb–Index Pinch + Wrist Move (Continuous when 3D CAD Viewport active):** Smoothly zooms (`pinch_delta`) and orbits (`orbit_dx`, `orbit_dy`) the 3D structural/CAD model in `CadViewport.tsx` without hijacking the Windows OS mouse cursor.

### FR-4: Civil Engineering CAD, Structural & BIM Automation (Pluggable Architecture)
* **Pluggable Adapter Registry (`mcp_servers/cad_registry.json`):**
  Every CAD or structural tool registers as a standardized MCP adapter entry so future software (FreeCAD, `build123d`, `IfcOpenShell`, ETABS, SolidWorks, Fusion 360) can be added by dropping a folder in `mcp_servers/` and adding one JSON entry—with zero changes to `core/` or `hud_app/`:

```json
{
  "adapters": [
    {
      "id": "autocad",
      "display_name": "AutoCAD",
      "mode": "hybrid_ezdxf_and_com",
      "enabled": true,
      "executable_hint": "acad.exe",
      "supported_outputs": [".dxf", ".svg", ".pdf"],
      "mcp_command": ["uv", "run", "mcp_servers/autocad_mcp/server.py"]
    },
    {
      "id": "staad_pro",
      "display_name": "STAAD.Pro",
      "mode": "openstaad_com",
      "enabled": true,
      "executable_hint": "StaadPro.exe",
      "supported_outputs": [".std", ".json", ".csv"],
      "mcp_command": ["uv", "run", "mcp_servers/staad_mcp/server.py"]
    },
    {
      "id": "build123d",
      "display_name": "build123d Parametric B-Rep",
      "mode": "headless_mcp",
      "enabled": false,
      "supported_outputs": [".step", ".stl", ".dxf", ".svg"],
      "mcp_command": ["uvx", "build123d-mcp"]
    },
    {
      "id": "freecad_bim",
      "display_name": "FreeCAD BIM & Rebar",
      "mode": "headless_or_gui_mcp",
      "enabled": false,
      "supported_outputs": [".FCStd", ".step", ".ifc", ".csv"],
      "mcp_command": ["uv", "run", "mcp_servers/future_adapters/freecad_stub.py"]
    },
    {
      "id": "ifcopenshell",
      "display_name": "OpenBIM IFC4/4.3",
      "mode": "headless_mcp",
      "enabled": false,
      "supported_outputs": [".ifc", ".glb", ".csv"],
      "mcp_command": ["uv", "run", "mcp_servers/future_adapters/ifc_stub.py"]
    }
  ]
}
```

* **Day-1 Adapter 1 — AutoCAD (`mcp_servers/autocad_mcp/`):**
  * **Headless Mode (`ezdxf`):** Generates clean, zero-audit-error `.dxf` 2D plans, cross-sections, foundation layouts, rebar detailing sheets, and title blocks with proper layer standards, dimensions, text styles, and SVG/PNG preview renders for `CadViewport.tsx`.
  * **Live COM Mode (`pywin32`):** When `acad.exe` is running (and L1/L2 permission is granted), connects to `AutoCAD.Application` via COM to draw entities directly into the active drawing, query selected objects, or export drawings.
* **Day-1 Adapter 2 — STAAD.Pro (`mcp_servers/staad_mcp/`):**
  * Connects via Windows COM (`win32com.client.Dispatch("StaadPro.OpenSTAAD")`) to an open STAAD.Pro session.
  * Exposes typed MCP tools: `staad_get_model_summary`, `staad_add_nodes_and_beams`, `staad_assign_supports_and_properties`, `staad_add_load_cases` (Dead, Live, Wind/Seismic), `staad_run_analysis`, and `staad_extract_results` (nodal displacements, support reactions, max bending moments/shear forces, and steel/concrete design ratios).
* **Closed-Loop Validation & Engineering Disclaimer:**
  * Every CAD/structural generation tool MUST return geometric verification metadata (bounding box, entity count, layer audit, or structural equilibrium summary) plus a preview artifact (`.svg`, `.png`, `.step`, or `.glb`) so Alfred inspects its own output before reporting completion.
  * All generated CAD/structural deliverables carry an automatic metadata notice reminding the user to verify calculations and drawings against applicable codes (e.g., IS 456, IS 800, IS 1893, ACI, Eurocode) prior to construction use.

### FR-5 & FR-7: Multilingual Conversation & Hybrid Lifelong Voice
* **Supported Languages:** English, Hindi, Hinglish (code-switched Hindi-English), plus seamless switching to any other configured language.
* **Multilingual STT Router (`voice_daemon/stt_router.py`):**
  * Uses `faster-whisper` (`whisper-large-v3-turbo`) with explicit language hints (`en` or `hi`) rather than unreliable short-clip auto-detection, paired with **AI4Bharat IndicConformer 600M** (via local VEXYL-STT on CPU) for high-accuracy Indian English and Hindi/Hinglish technical vocabulary.
* **Hybrid TTS Router (`voice_daemon/tts_router.py`):**
  * **Primary Mode (`TTS_MODE=elevenlabs`):** Streams audio chunks over ElevenLabs WebSocket API using a custom-designed voice matching the **J.A.R.V.I.S. Vocal Profile** (composed late-30s British Received Pronunciation baritone, unhurried 145 WPM cadence, dry wit, close-mic studio clarity; Stability `0.70`, Similarity `0.75`, Style `0.15`).
  * **Zero-API Offline Fallback (`TTS_MODE=local`):** Runs **Piper (`piper1-gpl`)** on the Ryzen 9 CPU (0 MB VRAM, ~61 MB per voice, supporting English British male voices such as `en_GB-alan-medium` / `en_GB-northern_english_male-medium` and native Hindi voices `hi_IN-rohan-medium` / `hi_IN-pratham-medium`). Optional GPU zero-shot cloning via **ZONOS3-Mini** using `%USERPROFILE%\.openjarvis\voices\alfred_ref.wav`.
  * Automatically fails over to `local` within 500 ms if `ELEVENLABS_API_KEY` is unset, quota-exhausted, or internet connectivity drops.
* **Alfred Persona & Speech Normalization System Prompt (`core/config/system_prompts.py`):**
  * Instructs the LLM to respond as **Alfred**: calm, analytical, concise (1–3 sentences for casual turns), dry understated wit, addressing the user as `"sir"` sparingly.
  * **Spoken-Text Formatting Rules:** Prohibits markdown symbols (`*`, `#`, `` ` ``), bullet lists, emojis, and raw URLs during voice turns; expands numbers, dates, and engineering units into natural spoken words (e.g., `"sixteen December twenty twenty-six"`, `"twenty-five kilonewtons per meter"`) so TTS pronunciation stays flawless.

### FR-6: Socratic Tutor Agent & Spaced Repetition Engine
* **Custom `TutorAgent` (`core/tutor/agent.py`):**
  * Extends OpenJarvis `ToolUsingAgent` with `context_from_memory = true`.
  * **Pedagogy Loop:** (1) Probes baseline understanding, (2) builds intuition from first principles with step-by-step derivations, (3) issues a **Feynman Check** asking the user to explain the concept back, and (4) generates targeted practice problems.
* **Hybrid RAG Document Indexing:**
  * Uses OpenJarvis hybrid retrieval (SQLite FTS5 + dense embeddings + BM25) over `%USERPROFILE%\.openjarvis\library\civil_codes\` so lessons cite exact clauses and formulas from indexed textbooks and design standards.
* **SQLite FSRS v5 Scheduler (`core/tutor/fsrs_store.py`):**
  * Implements the Free Spaced Repetition Scheduler (`fsrs` Python package) backed by `%USERPROFILE%\.openjarvis\fsrs_tutor.db` (`cards` and `revlog` tables) to schedule active-recall reviews and surface due cards in the HUD `TODAY / SCHEDULE` panel.
* **HUD Whiteboard Integration:**
  * Streams structured `WhiteboardPayload` events containing **KaTeX** equations and **Mermaid** diagrams to `TutorBoard.tsx` while Alfred explains them verbally.

### FR-8: Sub-Second Duplex Voice Pipeline
* **Pipecat Frame Pipeline (`voice_daemon/pipeline.py`):**
  * Orchestrates `AudioInput -> SileroVADAnalyzer -> LocalSmartTurnAnalyzerV3 -> STTRouter -> OpenJarvis LLM Stream -> ClauseSplitter -> TTSRouter -> WebRTCAudioOutput`.
* **Latency & Naturalness Controls:**
  1. **Semantic Turn Detection:** `SileroVADAnalyzer` (`start_secs=0.2`, `stop_secs=0.192`) + `LocalSmartTurnAnalyzerV3` (ONNX, `< 50 ms` on Ryzen 9 CPU) distinguishes mid-sentence thinking pauses from completed turns.
  2. **Clause-Level Streaming:** Splits incoming LLM token streams on `. ? ! ; :` boundaries and immediately dispatches each clause to TTS so audio playback begins before the full reply finishes generating.
  3. **Fast-Path Reasoning Toggle:** Disables chain-of-thought thinking tokens for casual dialogue to achieve `< 900 ms` talkback delay; enables extended reasoning only when invoking CAD/STAAD tools, structural derivations, or web research.
  4. **WebRTC AEC & Barge-In:** Local WebRTC transport between `voice_daemon` and `hud_app` provides Acoustic Echo Cancellation (`AEC`) so speaker output never triggers self-interruption, while `should_interrupt=True` lets the user cut Alfred off mid-sentence cleanly.
  5. **Tool Execution Earcons:** Subscribes to OpenJarvis `EventBus` (`TOOL_CALL_START` / `TOOL_CALL_END`) to play a soft acoustic pulse and brief spoken status (*"Running the frame analysis in STAAD now, sir."*) while switching the HUD reactor ring to `THINKING`.

### FR-9: Real-Time World Awareness & Morning Digest
* **Local Web Search & Extraction MCP (`mcp_servers/web_search_mcp/`):**
  * Native Windows Python MCP server performing multi-engine web/news queries (via `duckduckgo-search` + RSS/news feeds, with optional self-hosted SearXNG endpoint support) and clean article extraction (`trafilatura` / `beautifulsoup4` / `crawl4ai`) so Alfred answers current world events, engineering standards updates, and technical queries with cited sources.
* **Scheduled Morning Digest (`core/digest/morning_brief.py`):**
  * Uses OpenJarvis's `[digest]` cron scheduler (`OperativeAgent`) to compile top world/tech/civil-engineering headlines, local weather, today's scheduled tasks, and due FSRS study cards into a concise spoken briefing triggered at morning wake-up.

### FR-10: Two-Mode Futuristic HUD ("ALFRED OS" Command Deck + Ambient Orb)
Built with **Tauri v2 (Rust + React 18 + TypeScript + Three.js / React Three Fiber)** matching the dark tactical reference HUD design:

* **Visual Design Tokens (`hud_app/src/theme/palettes.ts`):**
  * Base Canvas: Deep obsidian (`#060A0F`), translucent dark glass panels (`rgba(10, 17, 26, 0.82)`), 1 px hairline technical borders (`rgba(0, 229, 255, 0.22)`), crisp monospace telemetry typography (`JetBrains Mono` / `Inter`).
  * **Live Top-Bar Palette Switcher:** Switches CSS custom properties instantaneously between **`CYAN`** (default `#00E5FF`), **`BLUE`** (`#3B82F6`), **`EMBER`** (`#F59E0B`), and **`ICE`** (`#E2E8F0`).
* **Mode A — Ambient Transparent Click-Through Orb:**
  * Borderless (`decorations: false`), transparent (`transparent: true`), always-on-top (`alwaysOnTop: true`) floating **Three.js / R3F** concentric radial arc-reactor orb (`180x180 px`, dockable to screen corner).
  * Rust cursor-hitbox polling (`hit_test.rs`) passes mouse clicks through transparent pixels straight to AutoCAD, STAAD.Pro, or browsers beneath the orb, capturing clicks only inside the orb radius.
  * Orb shaders react in real time to `audio_rms` and `AssistantState` (`STANDBY`, `LISTENING`, `THINKING`, `SPEAKING`, `GESTURE_ACTIVE`).
* **Mode B — Full "ALFRED OS" Tactical Command Deck (Matching Reference Layout):**
  1. **Top Navigation Bar:**
     * Left: `ALFRED OS` badge + live sub-agent online counter (`e.g., 6 agents online`).
     * Center Tabs: `OVERVIEW`, `AGENTS`, `APPROVALS`, `TASKS`, `SCHEDULES`, `CAD VIEWER`, `TUTOR`.
     * Right: `PALETTE` selector (`CYAN` | `BLUE` | `EMBER` | `ICE`), Trust Level badge (`L0`–`L3`), TTS/Language pill (`11LABS / EN-HI`), and live digital clock + date (`HH:MM:SS` / `DAY DD MMM YYYY IST`).
  2. **Center Focal Stage:**
     * Dynamic time-of-day greeting (`"Good afternoon, sir."`) + live status subtitle (`"All local subsystems nominal. 1 action awaiting your approval."`).
     * **Concentric Radial Arc-Reactor Ring (Three.js / Canvas):** Segmented outer tick ring, rotating inner arc segments labeled with active agents, live audio waveform modulation, and central status readout (`FLEET LOAD` / active model & state).
  3. **Left Telemetry Column:**
     * **Card 1 — `USAGE & VRAM LIMITS`:** Segmented horizontal progress bars for **RTX 5050 VRAM** (`e.g., 5.2 / 8.0 GB`), **SYSTEM RAM** (`e.g., 9.8 / 15.2 GB`), and **ELEVENLABS / API QUOTA**.
     * **Card 2 — `TODAY / SCHEDULE`:** Countdown to next scheduled run (`NEXT RUN`), chronological list (`Morning brief`, `FSRS Civil Review`, `CAD Auto-Backup`, `World News Sync`) with status tags (`ON TIME`, `DUE`).
     * **Card 3 — `SYSTEM PULSE`:** Live SVG/Canvas sparkline graph of response latency (`ms`), context window utilization bar, queue depth, and task success rate.
  4. **Bottom Center — `WAITING ON YOU` (HITL Permission Queue):**
     * Displays pending `PermissionRequest` cards with agent badge (`AUTOCAD`, `STAAD`, `FILE_OPS`), exact command/path, risk tag (`LOW`, `MEDIUM`, `HIGH`), and tactile **`DENY`** and **`APPROVE`** buttons wired directly to `PermissionDecision`.
  5. **Right Operations Column:**
     * **Card 1 — `TELEMETRY / SPEND`:** Today's API spend (`$0.00` when purely local, or live ElevenLabs/cloud delta) vs. local compute savings breakdown.
     * **Card 2 — `AGENT ROSTER`:** Live roster table (`ALFRED` Orchestrator, `AUTOCAD` Drafting, `STAAD` Structural, `TUTOR` Pedagogy, `SCOUT` World Web, `VISION` Gestures) with status pills (`WORKING`, `ONLINE`, `NEEDS YOU`, `STANDBY`) and uptime.
     * **Card 3 — `ACTIVITY`:** Auto-scrolling timestamped live log of every tool call, CAD export, and security check.
  6. **Dedicated Workspace Tabs (`CAD VIEWER` & `TUTOR`):**
     * `CAD VIEWER`: Interactive 3D viewport powered by Three.js (`@thatopen/components` + `web-ifc` for `.ifc`, `occt-import-js` for `.step`, and sharp vector pan/zoom viewer for `.dxf`/`.svg`), supporting section planes, dimension readouts, and MediaPipe hand-gesture orbit/zoom.
     * `TUTOR`: Split-pane Socratic chat + **KaTeX** formula renderer + **Mermaid** structural diagram canvas + interactive FSRS flashcard review buttons (`Again`, `Hard`, `Good`, `Easy`).

### FR-11: Two-Tier Deterministic Termination
* **Tier 1 — Soft Standby (`"Stand down, Alfred"`):**
  * Handled in `voice_daemon` without touching the LLM. Immediately stops active TTS playback, closes the webcam if `vision_daemon` is active, collapses Mode B HUD to Mode A Ambient Orb (optional), and returns to low-power wake-word/double-clap listening.
* **Tier 2 — Hard Kill Switch (`"Shut down, Alfred"`):**
  * Executes **upstream of the LLM** via two redundant detectors: (1) a dedicated `openWakeWord` acoustic model trained specifically on `"Shut down, Alfred"` so it fires even if STT or the LLM freezes, and (2) a pre-LLM regex guard (`r"\bshut\s*down[\s,]*alfred\b"`) on raw STT output.
  * **Backup Physical Hotkey:** Global Windows hotkey `Ctrl+Alt+Shift+K` registered in Tauri Rust (`main.rs`) + `"Shut Down Alfred"` system-tray menu item.
  * **Clean Shutdown Sequence:** Broadcasts `AssistantState.SHUTTING_DOWN`, flushes SQLite WAL checkpoints (`memory.db`, `audit.db`, `fsrs_tutor.db`), releases microphone and webcam handles, terminates all child MCP processes, and exits cleanly within `1.5 seconds`.

---

## 6. Non-Functional Requirements & Quality Gates

1. **Voice Latency Target:** `< 900 ms` from end-of-speech (`vad_stop`) to first spoken audio frame on the RTX 5050 for casual conversational turns (reasoning disabled).
2. **Idle Resource Footprint:** `< 4%` average Ryzen 9 CPU usage and `< 200 MB` RAM when in `STANDBY` (with Ollama model unloaded or idle).
3. **Security & Privacy:** Zero external network traffic except explicit user-enabled ElevenLabs TTS, web search MCP queries, or user-approved cloud escalation. All loopback sockets bound strictly to `127.0.0.1`.
4. **Automated Verification:** Every phase MUST ship with a self-contained verification script (`scripts/verify_phase0.py` through `scripts/verify_phase5.py`) that exits `0` only when all acceptance checks pass.

---

## 7. Phased Implementation Plan (Execution Roadmap for Claude)

Claude MUST build and verify one phase at a time in strict order:

### Phase 0: Monorepo Scaffolding & IPC Contracts
* **Scope:** Initialize `/alfred-root` directory structure, `pyproject.toml` pinned to `requires-python = ">=3.11,<3.13"` with `uv` dependency groups (`core`, `voice`, `vision`, `cad`, `dev`), Pydantic v2 schemas in `shared/schemas/` + mirrored `types.ts`, `shared/bus.py` WebSocket pub/sub broker, `scripts/init_vault.ps1`, `.env.example`, and `.gitignore`.
* **Exit Gate (`scripts/verify_phase0.py`):** Confirms Python `< 3.14`, validates `uv.lock`, runs Pydantic round-trip serialization tests on all schemas, and verifies `%USERPROFILE%\.openjarvis\` directory creation.

### Phase 1: OpenJarvis Core, Permission Gateway & World Awareness
* **Scope:** Configure OpenJarvis (`127.0.0.1:8000/v1`) with Ollama (`Gemma 4 E4B` / `Qwen3.5-9B`), implement Default-Deny `PermissionGateway` (`core/security/gateway.py`) with hot-reloaded `permissions.toml` (`L0`–`L3`), wire `AuditLogger` (`audit.db`) and `GuardrailsEngine`, implement `web_search_mcp`, and configure `morning_brief.py`.
* **Exit Gate (`scripts/verify_phase1.py`):** Verifies `/v1/chat/completions` streaming response, proves `L0` blocks file writes, proves `L1` allows writes inside `~/AlfredWorkspace` while blocking `.env` reads, logs audit entries to `audit.db`, and fetches live cited world news.

### Phase 2: Always-On Triggers, Deterministic Kill Switch & Duplex Voice
* **Scope:** Build `voice_daemon/` (`audio_ring.py`, `openWakeWord` `"Alfred, Wake up"` + `"Shut down, Alfred"`, two-stage `scipy` + `yamnet.tflite` double-clap detector, pre-LLM kill switch) and the **Pipecat** streaming pipeline (`Silero VAD`, `LocalSmartTurnAnalyzerV3`, English/Hindi/Hinglish STT router, Hybrid `ElevenLabs` + `Piper` CPU TTS router, WebRTC AEC + barge-in, `EventBus` earcons).
* **Exit Gate (`scripts/verify_phase2.py`):** Verifies double-clap triggers while desk-knock synthetic audio is rejected, measures end-to-end voice turn latency (`< 900 ms` target), tests automatic fallback from ElevenLabs to local Piper TTS, and verifies `"Shut down, Alfred"` cleanly terminates child processes.

### Phase 3: Civil Engineering CAD/BIM Adapters & Socratic Tutor
* **Scope:** Implement `cad_registry.json`, `autocad_mcp` (`ezdxf` headless + `pywin32` live AutoCAD COM), `staad_mcp` (`OpenSTAAD` COM wrapper for geometry, loads, analysis, and result extraction), future adapter stubs (`build123d`, `FreeCAD`, `IfcOpenShell`), plus `TutorAgent` (Socratic + Feynman checks), SQLite FSRS v5 scheduler (`fsrs_tutor.db`), and OpenJarvis hybrid RAG PDF indexing.
* **Exit Gate (`scripts/verify_phase3.py`):** Generates a valid multi-layer reinforced concrete beam/footing `.dxf` + `.svg` preview via `autocad_mcp` (and tests STAAD.Pro COM connection when STAAD.Pro is running), indexes a sample civil engineering PDF, conducts a Socratic tutoring turn, and logs an FSRS review interval.

### Phase 4: Tauri v2 "ALFRED OS" HUD & Live 3D CAD Viewport
* **Scope:** Build `hud_app/` in Tauri v2 (Rust + React/TypeScript + Three.js/R3F) implementing Mode A (transparent click-through Ambient Orb with Rust cursor hitbox forwarding) and Mode B (full "ALFRED OS" tactical Command Deck matching the reference layout: Top Bar with `CYAN`/`BLUE`/`EMBER`/`ICE` Palette Switcher, Concentric Radial Arc-Reactor Ring, VRAM/RAM/Schedule/Pulse left column, `WAITING ON YOU` live HITL approval queue, Telemetry/Roster/Activity right column, `CadViewport.tsx` 3D/2D viewer, and `TutorBoard.tsx` KaTeX/Mermaid whiteboard).
* **Exit Gate (`scripts/verify_phase4.py`):** Launches Tauri window, verifies transparent click-through outside the Ambient Orb, renders a generated `.dxf`/`.step` file in `CadViewport.tsx`, and tests end-to-end HITL `APPROVE`/`DENY` round-trip from `PermissionGateway` to HUD and back.

### Phase 5: On-Demand MediaPipe Gesture Control & Windows Login Autostart
* **Scope:** Build `vision_daemon/` (MediaPipe `GestureRecognizer` + `HandLandmarker` WebSocket server, camera off in standby, 300 ms debounce), wire gestures to voice barge-in (`Open_Palm`), HITL approvals (`Thumb_Up`/`Thumb_Down`), HUD toggle (`Victory`), and 3D CAD orbit/zoom (`Pinch` + wrist tracking), run full-system latency/VRAM profiling, and create `scripts/install_autostart.ps1` (Windows Task Scheduler interactive user-session startup).
* **Exit Gate (`scripts/verify_phase5.py`):** Verifies camera stays off in `STANDBY`, activates on command, recognizes `Open_Palm` and `Thumb_Up` events over WebSocket, confirms Task Scheduler login registration, and passes full end-to-end integration checks.