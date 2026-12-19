"""Routines (PRD FR-13): named lists of steps in vault/routines.toml, run in order. Every step
goes through Alfred's permission gateway exactly as if the user had asked for it, so routines
can never do more than the trust level allows, and anything that asks still asks."""
import json
import shutil
import tomllib
from pathlib import Path
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolCall, ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from shared.vault import vault_dir

DEFAULT = Path(__file__).resolve().parents[1] / "config" / "routines_default.toml"
MAX_STEP_TEXT = 600  # per step, so a long brief does not crowd out the rest of the summary


def routines() -> dict:
    path = vault_dir() / "routines.toml"
    if not path.exists():
        shutil.copyfile(DEFAULT, path)
    return tomllib.loads(path.read_text(encoding="utf-8"))


def run(name: str, gateway=None) -> str:
    """Run a routine; returns one line per step for Alfred to summarise."""
    all_routines = routines()
    routine = all_routines.get(name)
    if routine is None:
        return f"No routine called '{name}'. Routines: {', '.join(all_routines) or 'none'}."
    if gateway is None:
        from core.security.audit import AuditLog
        from core.security.gateway import ApprovalQueueApprover, Gateway
        from core.security.policy import Policy
        gateway = Gateway(Policy(), AuditLog(), ApprovalQueueApprover(), agent_name="ROUTINE")
    out = []
    for i, step in enumerate(routine.get("steps", []), 1):
        if "say" in step:
            out.append(f"{i}. say: {step['say']}")
            continue
        tool = step.get("tool", "")
        if tool in ("run_routine", "") or not ToolRegistry.contains(tool):
            out.append(f"{i}. {tool or '?'}: not a tool Alfred has")
            continue
        call = ToolCall(id=f"routine-{name}-{i}", name=tool, arguments=json.dumps(step.get("args", {})))
        result = gateway.execute(call, lambda tc: ToolRegistry.get(tc.name)().execute(**json.loads(tc.arguments)))
        out.append(f"{i}. {tool}: {'ok' if result.success else 'FAILED'}: {str(result.content)[:MAX_STEP_TEXT]}")
        if not result.success and step.get("stop_on_fail"):
            out.append("Stopped here, because this step must succeed.")
            break
    return "\n".join(out)


@ToolRegistry.register("run_routine")
class RunRoutineTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="run_routine",
            description=("Run one of the user's routines by name (for example good_morning, "
                         "work_mode, wrap_up): several steps in a row. Afterwards, tell the user "
                         "briefly what was done and what failed. Say the 'say' lines as written."),
            parameters={"type": "object", "required": ["name"],
                        "properties": {"name": {"type": "string"}}},
            category="routines", timeout_seconds=300)

    def execute(self, **p: Any) -> ToolResult:
        try:
            return ToolResult(tool_name="run_routine", content=run(str(p.get("name") or "")))
        except tomllib.TOMLDecodeError as exc:
            return ToolResult(tool_name="run_routine", success=False,
                              content=f"routines.toml has a mistake on line {exc.lineno}: {exc.msg}")


@ToolRegistry.register("list_routines")
class ListRoutinesTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="list_routines", description="List the user's routines and what they do.",
                        parameters={"type": "object", "properties": {}}, category="routines",
                        timeout_seconds=10)

    def execute(self, **p: Any) -> ToolResult:
        try:
            rs = routines()
        except tomllib.TOMLDecodeError as exc:
            return ToolResult(tool_name="list_routines", success=False,
                              content=f"routines.toml has a mistake on line {exc.lineno}: {exc.msg}")
        return ToolResult(tool_name="list_routines", content="\n".join(
            f"{n}: {r.get('description', '')}" + (f" (runs at {r['at']})" if r.get("at") else "")
            for n, r in rs.items()) or "No routines.")
