"""'While you were away': one true sentence about what happened since Alfred last talked to the
user, built from the audit log and the reminders store, never from the LLM (PRD FR-12)."""
from collections.abc import Callable
from datetime import UTC, datetime

from core.security.audit import AuditLog
from shared import reminders

WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]


def count(n: int, thing: str) -> str:
    word = WORDS[n] if n < len(WORDS) else str(n)
    return f"{word} {thing}{'' if n == 1 else 's'}"


def summary(since: datetime, audit: AuditLog | None = None,
            new_mail: Callable[[datetime], int | None] | None = None) -> str:
    """'' when nothing happened, else e.g. 'While you were away, sir: two reminders came due,
    and one request timed out, so I didn't go ahead.'"""
    rows = (audit or AuditLog()).since(since.astimezone(UTC).isoformat())
    fired = reminders.fired_between(since, datetime.now(since.tzinfo))
    timed_out = sum(by == "timeout_deny" for _, _, by in rows)
    ran = sum(decision in ("allowed", "approved") for _, decision, _ in rows)
    if new_mail is None:
        from core.tools.mail import unread_since as new_mail
    mail = new_mail(since) or 0  # FR-14; 0 when Gmail isn't connected
    parts = []
    if fired:
        parts.append(f"{count(fired, 'reminder')} came due")
    if ran:
        parts.append(f"I completed {count(ran, 'task')}")
    if mail:
        parts.append(f"{count(mail, 'new email')} arrived")
    if timed_out:
        parts.append(f"{count(timed_out, 'request')} timed out without your answer, so I didn't go ahead")
    if not parts:
        return ""
    body = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + ", and " + parts[-1]
    return f"While you were away, sir: {body}."
