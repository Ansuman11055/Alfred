from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from shared.schemas import now_utc


class TrustLevel(str, Enum):
    L0_SAFE_CHAT = "L0"
    L1_ENGINEERING_SANDBOX = "L1"
    L2_CONTROLLED_DESKTOP = "L2"
    L3_TEMPORARY_ADMIN = "L3"


class PermissionRequest(BaseModel):
    request_id: str
    agent_name: str  # "AUTOCAD", "STAAD", "FILE_OPS", "SCOUT"
    tool_name: str
    action_category: Literal["read", "write", "execute", "delete", "network"]
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    target_resource: str
    arguments_preview: str
    created_at: datetime = Field(default_factory=now_utc)


class PermissionDecision(BaseModel):
    request_id: str
    approved: bool
    decided_by: Literal["hud_click", "voice_confirm", "terminal", "gesture_thumb", "timeout_deny"]
    timestamp: datetime = Field(default_factory=now_utc)
