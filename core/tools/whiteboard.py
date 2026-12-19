"""whiteboard (FR-5): while teaching, Alfred writes the key formulas and steps on the HUD. It
shares the CAD viewer's place in the centre for viewer_seconds, then the core returns."""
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
                         "explain. Write formulas in plain Unicode, e.g. 'Asv/(b·sv) ≥ 0.4/(0.87·fy)', "
                         "'τv = Vu/(b·d)'; no LaTeX."),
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


HOLOGRAM = vault_dir() / "hud" / "hologram.json"


def pick_design(name: str):
    """The newest drawing preview or STAAD frame in CAD_Projects whose file name contains `name`
    (all of them when `name` is empty)."""
    from cad import PROJECTS
    if not PROJECTS.exists():
        return None
    key = name.lower().replace(" ", "").replace("_", "")  # "beam 6m", "Beam_6m" -> beam6m
    files = [f for pattern in ("*.svg", "*.std.frame.json") for f in PROJECTS.glob(pattern)
             if key in f.name.lower().replace(" ", "").replace("_", "")]
    return max(files, key=lambda f: f.stat().st_mtime, default=None)


@ToolRegistry.register("hologram")
class HologramTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="hologram",
            description=("Open or close the HUD hologram. action 'show' puts a saved drawing or STAAD frame "
                         "over the core (name: part of its file name, e.g. 'beam B2'; empty = the newest). "
                         "action 'close' hides it. Use when the user says 'show me ... hologram' or 'close the hologram'."),
            parameters={"type": "object", "required": ["action"], "properties": {
                "action": {"type": "string", "enum": ["show", "close"]},
                "name": {"type": "string"}}},
            category="tutor", timeout_seconds=10)

    def execute(self, **p: Any) -> ToolResult:
        import time
        HOLOGRAM.parent.mkdir(parents=True, exist_ok=True)
        if p.get("action") == "close":
            HOLOGRAM.write_text(json.dumps({"closed_at": time.time()}), encoding="utf-8")
            return ToolResult(tool_name="hologram", content="Hologram closed.")
        found = pick_design(str(p.get("name") or ""))
        if found is None:
            return ToolResult(tool_name="hologram", success=False,
                              content=f"No drawing or frame matching '{p.get('name', '')}' in CAD_Projects.")
        HOLOGRAM.write_text(json.dumps({"file": str(found), "at": time.time()}), encoding="utf-8")
        return ToolResult(tool_name="hologram", content=f"Showing {found.stem} on the HUD.")
