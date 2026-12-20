"""whiteboard (FR-5): while teaching, Alfred writes the key formulas and steps on the HUD. It
opens over the core for viewer_seconds, then the core returns."""
import json
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from shared.vault import vault_dir

BOARD = vault_dir() / "hud" / "whiteboard.json"


def show(title: str, lines: list[str]) -> None:
    """Put a title and up to 8 lines in the HUD's centre viewer."""
    BOARD.parent.mkdir(parents=True, exist_ok=True)
    BOARD.write_text(json.dumps({"title": title[:80], "lines": [str(x)[:120] for x in lines][:8]},
                                ensure_ascii=False), encoding="utf-8")


@ToolRegistry.register("whiteboard")
class WhiteboardTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="whiteboard",
            description=("Show a short title and up to 8 lines (formulas, steps) on the HUD while you "
                         "explain. Write formulas in plain Unicode, e.g. 'v = u + a·t', "
                         "'E = m·c²'; no LaTeX."),
            parameters={"type": "object", "required": ["title", "lines"], "properties": {
                "title": {"type": "string"},
                "lines": {"type": "array", "items": {"type": "string"}}}},
            category="tutor", timeout_seconds=10)

    def execute(self, **p: Any) -> ToolResult:
        lines = [str(x)[:120] for x in (p.get("lines") or [])][:8]
        if not lines:
            return ToolResult(tool_name="whiteboard", success=False, content="Nothing to show.")
        show(str(p.get("title") or ""), lines)
        return ToolResult(tool_name="whiteboard", content="On the HUD.")


@ToolRegistry.register("show_plan")
class ShowPlanTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="show_plan",
            description=("Before a job with 3 or more actions, show the numbered steps on the HUD so the "
                         "user sees what you are about to do; say them in one sentence, then start. "
                         "Approvals still come per step."),
            parameters={"type": "object", "required": ["steps"], "properties": {
                "steps": {"type": "array", "items": {"type": "string"}}}},
            category="tutor", timeout_seconds=10)

    def execute(self, **p: Any) -> ToolResult:
        steps = [str(s) for s in (p.get("steps") or [])][:8]
        if not steps:
            return ToolResult(tool_name="show_plan", success=False, content="No steps given.")
        show("PLAN", [f"{i}. {s}" for i, s in enumerate(steps, 1)])
        return ToolResult(tool_name="show_plan", content="Plan is on the HUD.")


def close() -> None:
    """"Close it": take the board off the HUD."""
    BOARD.unlink(missing_ok=True)
