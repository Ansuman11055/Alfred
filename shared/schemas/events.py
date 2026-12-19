from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field

from shared.schemas import now_utc
from shared.schemas.security import PermissionRequest, TrustLevel


class AssistantState(str, Enum):
    STANDBY = "standby"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    GESTURE_ACTIVE = "gesture"  # optional Phase 5
    SHUTTING_DOWN = "shutdown"


class VoiceEvent(BaseModel):
    event_type: Literal["wake", "double_clap", "standby", "hard_kill",
                        "vad_start", "vad_stop", "transcript", "audio_level"]
    trigger_source: str | None = None  # "oww:alfred_wake_up", "clap_dsp", "regex", "hotkey"
    transcript: str | None = None
    language: str | None = None  # whisper-detected: "en", "hi"
    audio_rms: float = Field(default=0.0, ge=0.0, le=1.0)
    latency_ms: float | None = None
    timestamp: datetime = Field(default_factory=now_utc)


class GestureEvent(BaseModel):  # optional Phase 5
    gesture_name: Literal["Open_Palm", "Closed_Fist", "Pointing_Up", "Thumb_Up",
                          "Thumb_Down", "Victory", "Pinch", "None"]
    handedness: Literal["Left", "Right", "Unknown"] = "Unknown"
    confidence: float = Field(ge=0.0, le=1.0)
    wrist_x: float = 0.0
    wrist_y: float = 0.0
    pinch_delta: float = 0.0
    orbit_dx: float = 0.0
    orbit_dy: float = 0.0
    timestamp: datetime = Field(default_factory=now_utc)


class AgentStatusItem(BaseModel):
    name: str  # "ALFRED", "AUTOCAD", "STAAD", "TUTOR", "SCOUT"
    role: str
    status: Literal["ONLINE", "WORKING", "NEEDS YOU", "STANDBY", "OFFLINE"]
    elapsed_label: str


class HudTelemetry(BaseModel):
    state: AssistantState
    trust_level: TrustLevel
    l3_expires_in_sec: int | None = None
    active_palette: Literal["CYAN", "BLUE", "EMBER", "ICE"] = "CYAN"
    tts_engine: Literal["zonos", "piper"] = "zonos"
    llm_model: str
    vram_used_gb: float
    vram_total_gb: float = 8.0
    ram_used_gb: float
    ram_total_gb: float = 15.2
    last_turn_latency_ms: float
    tokens_per_sec: float
    uptime_sec: int
    sessions_today: int
    agents: list[AgentStatusItem]
    pending_approvals: list[PermissionRequest]
    recent_activity: list[dict[str, str]]  # [{"time","agent","message"}]


# Bus topics. The bus routes on topic only; payload validation is the receiver's job.
Topic = Literal[
    "voice", "gesture", "telemetry", "permission.request", "permission.decision",
    "activity", "whiteboard", "cad.artifact", "control",
]


class BusMessage(BaseModel):
    topic: Topic
    data: dict[str, Any]
    timestamp: datetime = Field(default_factory=now_utc)
