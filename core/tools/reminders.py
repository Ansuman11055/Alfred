"""Reminder and timer tools; the voice daemon speaks them when due (shared/reminders.py)."""
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from shared.reminders import add, finish, parse_when, pending, spoken_time


@ToolRegistry.register("set_reminder")
class SetReminderTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="set_reminder",
            description=("Set a reminder or timer: Alfred will say the text out loud when it is "
                         "due. Give either minutes_from_now (timers, 'in 20 minutes') or at "
                         "('18:30', '6 pm', '2026-12-25 09:00'; Indian time)."),
            parameters={"type": "object", "required": ["text"], "properties": {
                "text": {"type": "string", "description": "What to remind the user about."},
                "minutes_from_now": {"type": "number"},
                "at": {"type": "string"}}},
            category="reminders", timeout_seconds=10)

    def execute(self, **p: Any) -> ToolResult:
        try:
            due = parse_when(p.get("minutes_from_now"), p.get("at"))
        except ValueError as exc:
            return ToolResult(tool_name="set_reminder", success=False, content=str(exc))
        text = str(p.get("text") or "").strip()[:300] or "your reminder"
        rid = add(due, text)
        return ToolResult(tool_name="set_reminder",
                          content=f"Reminder {rid} set for {spoken_time(due)}: {text}")


@ToolRegistry.register("list_reminders")
class ListRemindersTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="list_reminders", description="List the reminders still to come.",
                        parameters={"type": "object", "properties": {}}, category="reminders",
                        timeout_seconds=10)

    def execute(self, **p: Any) -> ToolResult:
        rows = pending()
        return ToolResult(tool_name="list_reminders", content="\n".join(
            f"{i}: {spoken_time(d)}: {t}" for i, d, t in rows) or "No reminders.")


@ToolRegistry.register("cancel_reminder")
class CancelReminderTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="cancel_reminder", description="Cancel a reminder by its number.",
                        parameters={"type": "object", "required": ["id"],
                                    "properties": {"id": {"type": "integer"}}},
                        category="reminders", timeout_seconds=10)

    def execute(self, **p: Any) -> ToolResult:
        ok = finish(int(p.get("id") or 0))
        return ToolResult(tool_name="cancel_reminder", success=ok,
                          content="Cancelled." if ok else "No such reminder.")
