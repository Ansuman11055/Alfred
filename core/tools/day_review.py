"""day_review: the facts for the evening review (what got done today, what is due tomorrow), from
Alfred's own records, never guessed. The evening_review routine runs it at 21:00."""
from datetime import UTC, datetime, timedelta
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from core.security.audit import AuditLog
from shared import cards, reminders

SKIP = {"list_folder", "list_windows", "list_reminders", "due_cards", "system_status", "memory_list", "recall"}


def facts(now: datetime | None = None) -> str:
    now = now or datetime.now(reminders.TZ)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    done: dict[str, int] = {}
    for tool, decision, _ in AuditLog().since(start.astimezone(UTC).isoformat()):
        if decision in ("allowed", "approved") and tool not in SKIP:
            done[tool] = done.get(tool, 0) + 1
    tomorrow = (start + timedelta(days=1)).date()
    due_tomorrow = [t for _, d, t in reminders.pending() if d.astimezone(reminders.TZ).date() == tomorrow]
    lines = ["Done today: " + (", ".join(f"{t} x{n}" for t, n in sorted(done.items())) or "nothing logged"),
             "Reminders tomorrow: " + ("; ".join(due_tomorrow) or "none"),
             f"Revision cards due by tomorrow night: {cards.due_count(datetime.combine(tomorrow, datetime.max.time(), reminders.TZ))}"]
    try:
        from core.digest.google_calendar import events_today
        ev = events_today()  # shortcut: today's calendar only; tomorrow's needs a date argument there
        if ev is not None:
            lines.append("Calendar today: " + ("; ".join(f"{e['start']} {e['title']}" for e in ev) or "empty"))
    except Exception:  # noqa: BLE001, S110 - an expired token must not sink the review
        pass
    return "\n".join(lines)


@ToolRegistry.register("day_review")
class DayReviewTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="day_review",
            description=("Facts for an evening review: what Alfred did today, reminders and revision "
                         "cards due tomorrow. Summarise in 3-4 spoken sentences and offer to put study "
                         "blocks for tomorrow on the Alfred calendar."),
            parameters={"type": "object", "properties": {}}, category="digest", timeout_seconds=30)

    def execute(self, **p: Any) -> ToolResult:
        return ToolResult(tool_name="day_review", content=facts())
