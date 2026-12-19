"""Proactive check-ins (PRD #62): every 30 minutes on standby, Alfred says something only if it
matters: new important mail, a calendar event about to start, revision cards due (once a day).
Silent at night (23:00-07:00) and when there is nothing to say."""
from datetime import datetime, timedelta

EVERY_S = 1800
QUIET = (23, 7)  # hours: from 23:00 until 07:00


def quiet(now: datetime) -> bool:
    return now.hour >= QUIET[0] or now.hour < QUIET[1]


def compose(mail: int, events: list[str], cards: int) -> str:
    """One sentence from what was found, or '' when there is nothing worth saying."""
    parts = []
    if events:
        parts.append(f"{events[0]} starts soon" if len(events) == 1 else f"{len(events)} events start soon")
    if mail:
        parts.append(f"{mail} new important email{'s' * (mail != 1)}")
    if cards:
        parts.append(f"{cards} revision card{'s are' if cards != 1 else ' is'} due")
    if not parts:
        return ""
    return "Sir, " + (parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]) + "."


def soon(events: list[dict], now: datetime, minutes: int = 30) -> list[str]:
    """Titles of today's events that start within the next `minutes`."""
    out = []
    for e in events or []:
        try:
            h, m = map(int, e["start"].split(":"))
        except (ValueError, KeyError):
            continue  # "all day"
        start = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if now < start <= now + timedelta(minutes=minutes):
            out.append(e.get("title", "An event"))
    return out


def gather(now: datetime, last: datetime, cards_said_on: str) -> tuple[str, bool]:
    """(sentence, cards_mentioned). Network calls are best effort: a failure just says less."""
    mail, events, cards = 0, [], 0
    try:
        from core.tools.mail import important_since
        mail = important_since(last) or 0
    except Exception:  # noqa: BLE001, S110 - Gmail down or not connected: skip mail
        pass
    try:
        from core.digest.google_calendar import events_today
        events = soon(events_today() or [], now)
    except Exception:  # noqa: BLE001, S110 - calendar down: skip events
        pass
    if cards_said_on != f"{now:%Y-%m-%d}":
        from shared.cards import due_count
        cards = due_count()
    return compose(mail, events, cards), bool(cards)
