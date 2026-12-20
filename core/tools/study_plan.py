"""plan_study (feature idea 11): give an exam, its date and the topics; Alfred spreads one study
session a day up to the exam on the 'Alfred' Google calendar, the last day kept for full
revision, each session ending with a card review. One approval for the whole plan."""
from datetime import date, datetime, time, timedelta
from typing import Any

import httpx
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

MAX_DAYS = 45  # a longer run-up is better planned in parts than as 60 calendar events
CARDS = "Finish with your due revision cards: say 'Alfred, quiz me'."


def make_plan(exam: str, exam_day: date, topics: list[str], today: date) -> list[tuple[date, str, str]]:
    """[(day, title, notes)] from tomorrow to the day before the exam. Each topic gets a day
    (several share a day when time is short); spare days go to a second pass; the last day is
    full revision."""
    days = [today + timedelta(d) for d in range(1, (exam_day - today).days)][-MAX_DAYS:]
    topics = [t.strip() for t in topics if t.strip()] or [exam]
    if not days:
        return []
    if len(days) == 1:
        return [(days[0], f"{exam}: full revision", "All topics: " + ", ".join(topics) + ". " + CARDS)]
    study, last = days[:-1], days[-1]
    plan = []
    if len(topics) >= len(study):  # short on time: share days
        per = -(-len(topics) // len(study))
        chunks = [topics[i:i + per] for i in range(0, len(topics), per)]
        for day, chunk in zip(study, chunks):
            plan.append((day, f"{exam}: {', '.join(chunk)}", CARDS))
    else:  # first pass over every topic, then revise them again in order
        for i, day in enumerate(study):
            t = topics[i % len(topics)]
            plan.append((day, f"{exam}: {'revise ' if i >= len(topics) else ''}{t}", CARDS))
    plan.append((last, f"{exam}: full revision and a past paper", "All topics: " + ", ".join(topics) + ". " + CARDS))
    return plan


@ToolRegistry.register("plan_study")
class PlanStudyTool(BaseTool):
    is_local = False

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="plan_study",
            description=("Make a revision plan for an exam: one study session a day until the exam on the "
                         "'Alfred' Google calendar (with reminders), the last day for full revision. "
                         "Use when the user gives an exam date and topics to cover."),
            parameters={"type": "object", "required": ["exam", "exam_date", "topics"], "properties": {
                "exam": {"type": "string", "description": "e.g. 'Physics end-sem'"},
                "exam_date": {"type": "string", "description": "YYYY-MM-DD"},
                "topics": {"type": "array", "items": {"type": "string"}},
                "start_time": {"type": "string", "description": "HH:MM, default 18:00"},
                "minutes": {"type": "integer", "description": "Session length, default 90"}}},
            category="calendar", timeout_seconds=120)

    def execute(self, **p: Any) -> ToolResult:
        from core.digest.google_calendar import add_event
        from shared.vault import local_tz
        tz = local_tz()
        try:
            exam_day = date.fromisoformat(str(p.get("exam_date")))
            at = time.fromisoformat(str(p.get("start_time") or "18:00"))
        except ValueError:
            return ToolResult(tool_name="plan_study", success=False,
                              content="Give the exam date as YYYY-MM-DD and the time as HH:MM.")
        exam = str(p.get("exam") or "Exam").strip()[:80]
        plan = make_plan(exam, exam_day, list(p.get("topics") or []), datetime.now(tz).date())
        if not plan:
            return ToolResult(tool_name="plan_study", success=False, content="The exam is too soon to plan for.")
        added = 0
        try:
            for day, title, notes in plan:
                add_event(title, datetime.combine(day, at, tz), int(p.get("minutes") or 90), 10, notes)
                added += 1
        except (PermissionError, httpx.HTTPError) as exc:
            return ToolResult(tool_name="plan_study", success=False,
                              content=f"Added {added} of {len(plan)} sessions, then Google Calendar refused ({type(exc).__name__}).")
        try:  # the plan on the HUD too
            from core.tools import whiteboard
            whiteboard.show("STUDY PLAN", [f"{d:%a %d %b}: {t.split(': ', 1)[1]}" for d, t, _ in plan][:10])
        except Exception:  # the HUD is optional
            pass
        return ToolResult(tool_name="plan_study",
                          content=f"Planned {added} sessions for {exam}, {plan[0][0]:%d %b} to {plan[-1][0]:%d %b}, at {at:%H:%M}.")
