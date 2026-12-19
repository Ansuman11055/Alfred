// Mirror of shared/schemas/*.py. Kept in sync by tests/test_types_mirror.py.
// Datetimes travel as ISO-8601 strings.

export type AssistantState = "standby" | "listening" | "thinking" | "speaking" | "gesture" | "shutdown";
export type TrustLevel = "L0" | "L1" | "L2" | "L3";

export interface VoiceEvent {
  event_type: "wake" | "double_clap" | "standby" | "hard_kill" | "vad_start" | "vad_stop" | "transcript" | "audio_level";
  trigger_source: string | null;
  transcript: string | null;
  language: string | null;
  audio_rms: number;
  latency_ms: number | null;
  timestamp: string;
}

export interface GestureEvent {
  gesture_name: "Open_Palm" | "Closed_Fist" | "Pointing_Up" | "Thumb_Up" | "Thumb_Down" | "Victory" | "Pinch" | "None";
  handedness: "Left" | "Right" | "Unknown";
  confidence: number;
  wrist_x: number;
  wrist_y: number;
  pinch_delta: number;
  orbit_dx: number;
  orbit_dy: number;
  timestamp: string;
}

export interface PermissionRequest {
  request_id: string;
  agent_name: string;
  tool_name: string;
  action_category: "read" | "write" | "execute" | "delete" | "network";
  risk_level: "LOW" | "MEDIUM" | "HIGH";
  target_resource: string;
  arguments_preview: string;
  created_at: string;
}

export interface PermissionDecision {
  request_id: string;
  approved: boolean;
  decided_by: "hud_click" | "voice_confirm" | "terminal" | "gesture_thumb" | "timeout_deny";
  timestamp: string;
}

export interface AgentStatusItem {
  name: string;
  role: string;
  status: "ONLINE" | "WORKING" | "NEEDS YOU" | "STANDBY" | "OFFLINE";
  elapsed_label: string;
}

export interface HudTelemetry {
  state: AssistantState;
  trust_level: TrustLevel;
  l3_expires_in_sec: number | null;
  active_palette: "CYAN" | "BLUE" | "EMBER" | "ICE";
  tts_engine: "zonos" | "piper";
  llm_model: string;
  vram_used_gb: number;
  vram_total_gb: number;
  ram_used_gb: number;
  ram_total_gb: number;
  last_turn_latency_ms: number;
  tokens_per_sec: number;
  uptime_sec: number;
  sessions_today: number;
  agents: AgentStatusItem[];
  pending_approvals: PermissionRequest[];
  recent_activity: Record<string, string>[];
}

export type Topic =
  | "voice" | "gesture" | "telemetry" | "permission.request" | "permission.decision"
  | "activity" | "whiteboard" | "cad.artifact" | "control";

export interface BusMessage {
  topic: Topic;
  data: Record<string, unknown>;
  timestamp: string;
}

export interface CadAdapterManifest {
  id: string;
  display_name: string;
  mode: string;
  enabled: boolean;
  executable_hint: string | null;
  supported_outputs: string[];
  module: string;
  tools: Record<string, "read" | "create" | "write">;
}

export interface CadCommand {
  adapter_id: string;
  tool_name: string;
  arguments: Record<string, unknown>;
}

export interface CadArtifactResult {
  adapter_id: string;
  success: boolean;
  artifact_paths: string[];
  preview_path: string | null;
  preview_kind: "svg" | "staad_frame" | null;
  verification: Record<string, unknown>;
  disclaimer: string;
  error: string | null;
}

export interface TutorCard {
  card_id: number;
  front: string;
  back: string;
  topic: string;
  due: string;
  source_citation: string | null;
}

export interface ReviewLog {
  card_id: number;
  rating: "again" | "hard" | "good" | "easy";
  reviewed_at: string;
  next_due: string;
}

export interface WhiteboardPayload {
  title: string;
  katex: string[];
  mermaid: string | null;
  note: string | null;
}
