from datetime import timedelta

import pytest
from pydantic import ValidationError

from shared.schemas import now_utc
from shared.schemas.cad import CadAdapterManifest, CadArtifactResult, CadCommand
from shared.schemas.events import (
    AgentStatusItem,
    AssistantState,
    BusMessage,
    GestureEvent,
    HudTelemetry,
    VoiceEvent,
)
from shared.schemas.security import PermissionDecision, PermissionRequest, TrustLevel
from shared.schemas.tutor import ReviewLog, TutorCard, WhiteboardPayload

REQ = PermissionRequest(request_id="r1", agent_name="AUTOCAD", tool_name="write_dxf",
                        action_category="write", risk_level="MEDIUM",
                        target_resource="~/CAD_Projects/beam.dxf", arguments_preview="{}")

SAMPLES = [
    VoiceEvent(event_type="transcript", transcript="नमस्ते Alfred", language="hi", audio_rms=0.4),
    GestureEvent(gesture_name="Thumb_Up", confidence=0.9),
    REQ,
    PermissionDecision(request_id="r1", approved=True, decided_by="terminal"),
    HudTelemetry(state=AssistantState.THINKING, trust_level=TrustLevel.L1_ENGINEERING_SANDBOX,
                 llm_model="gemma4:e4b", vram_used_gb=5.2, ram_used_gb=9.8,
                 last_turn_latency_ms=950.0, tokens_per_sec=42.0, uptime_sec=60,
                 sessions_today=1,
                 agents=[AgentStatusItem(name="ALFRED", role="Orchestrator", status="ONLINE",
                                         elapsed_label="idle")],
                 pending_approvals=[REQ],
                 recent_activity=[{"time": "15:57:10", "agent": "STAAD", "message": "ok"}]),
    BusMessage(topic="voice", data={"event_type": "wake"}),
    CadAdapterManifest(id="autocad", display_name="AutoCAD", mode="hybrid_ezdxf_and_com",
                       supported_outputs=[".dxf"], module="cad.autocad",
                       tools={"cad_draw_beam": "create"}),
    CadCommand(adapter_id="autocad", tool_name="draw_beam", arguments={"span_m": 5}),
    CadArtifactResult(adapter_id="autocad", success=True, artifact_paths=["b.dxf"],
                      preview_path="b.svg", preview_kind="svg",
                      verification={"entities": 12}),
    TutorCard(card_id=1, front="Q", back="A", topic="RCC", due=now_utc()),
    ReviewLog(card_id=1, rating="good", next_due=now_utc() + timedelta(days=3)),
    WhiteboardPayload(title="Flexure", katex=[r"M_u = 0.138 f_{ck} b d^2"], mermaid="graph TD; A-->B"),
]


@pytest.mark.parametrize("obj", SAMPLES, ids=lambda o: type(o).__name__)
def test_json_round_trip(obj):
    assert type(obj).model_validate_json(obj.model_dump_json()) == obj


def test_timestamps_are_timezone_aware():
    assert VoiceEvent(event_type="wake").timestamp.tzinfo is not None


@pytest.mark.parametrize("bad", [
    lambda: VoiceEvent(event_type="wake", audio_rms=1.5),
    lambda: GestureEvent(gesture_name="Wave", confidence=0.5),
    lambda: BusMessage(topic="nope", data={}),
    lambda: PermissionDecision(request_id="r", approved=True, decided_by="llm"),
])
def test_rejects_invalid(bad):
    with pytest.raises(ValidationError):
        bad()
