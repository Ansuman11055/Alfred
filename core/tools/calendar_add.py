"""calendar_add: put an event with a reminder on Alfred's own Google calendar (never the user's
main one: the token only has calendar.app.created for writing). The gateway asks every time."""
from typing import Any

import httpx
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from core.digest.google_calendar import add_event
from shared.reminders import parse_when, spoken_time


@ToolRegistry.register("calendar_add")
class CalendarAddTool(BaseTool):
    is_local = False

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="calendar_add",
            description=("Add an event with a reminder to the 'Alfred' Google calendar, so it shows "
                         "and notifies on the user's phone even when the PC is off. Give at ('18:30', "
                         "'6 pm', '2026-12-25 09:00'; Indian time) or minutes_from_now."),
            parameters={"type": "object", "required": ["title"], "properties": {
                "title": {"type": "string"},
                "at": {"type": "string"}, "minutes_from_now": {"type": "number"},
                "duration_minutes": {"type": "integer", "description": "Default 30."},
                "remind_minutes_before": {"type": "integer", "description": "Default 10."},
                "notes": {"type": "string"}}},
            category="calendar", timeout_seconds=30)

    def execute(self, **p: Any) -> ToolResult:
        title = str(p.get("title") or "").strip()[:200]
        if not title:
            return ToolResult(tool_name="calendar_add", success=False, content="The event needs a title.")
        try:
            start = parse_when(p.get("minutes_from_now"), p.get("at"))
            add_event(title, start, int(p.get("duration_minutes") or 30),
                      int(p.get("remind_minutes_before") if p.get("remind_minutes_before") is not None else 10),
                      str(p.get("notes") or "")[:1000])
        except (ValueError, PermissionError) as exc:
            return ToolResult(tool_name="calendar_add", success=False, content=str(exc))
        except httpx.HTTPError as exc:
            return ToolResult(tool_name="calendar_add", success=False,
                              content=f"Google Calendar didn't accept it ({type(exc).__name__}).")
        return ToolResult(tool_name="calendar_add", content=f"Added '{title}' to the Alfred calendar for {spoken_time(start)}.")
