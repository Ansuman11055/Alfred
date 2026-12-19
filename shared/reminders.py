"""Reminder store, shared by the server's tools (core/tools/reminders.py) and the voice daemon,
which speaks them. The server's tools write them to vault/reminders.db; the voice daemon
checks it every few seconds and speaks each one when it falls due (or as soon as Alfred is back,
if the PC was asleep or he was off at the time)."""
import re
import sqlite3
from datetime import datetime, timedelta
from typing import Any

from shared.vault import local_tz, vault_dir

TZ = local_tz()


def db() -> sqlite3.Connection:
    con = sqlite3.connect(vault_dir() / "reminders.db", timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY, due TEXT NOT NULL, "
                "text TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0)")
    return con


def add(due: datetime, text: str) -> int:
    with db() as con:
        return con.execute("INSERT INTO reminders (due, text) VALUES (?, ?)",
                           (due.isoformat(), text)).lastrowid


def pending() -> list[tuple[int, datetime, str]]:
    with db() as con:
        rows = con.execute("SELECT id, due, text FROM reminders WHERE done = 0 ORDER BY due").fetchall()
    return [(i, datetime.fromisoformat(d), t) for i, d, t in rows]


def due_now(now: datetime | None = None) -> list[tuple[int, datetime, str]]:
    now = now or datetime.now(TZ)
    return [r for r in pending() if r[1] <= now]


def fired_between(start: datetime, end: datetime) -> int:
    """How many reminders came due (and were said) in this window."""
    with db() as con:
        rows = con.execute("SELECT due FROM reminders WHERE done = 1").fetchall()
    return sum(start <= datetime.fromisoformat(d) <= end for (d,) in rows)


def finish(reminder_id: int) -> bool:
    with db() as con:
        return con.execute("UPDATE reminders SET done = 1 WHERE id = ? AND done = 0",
                           (reminder_id,)).rowcount == 1


def parse_when(minutes: Any = None, at: Any = None, now: datetime | None = None) -> datetime:
    """minutes from now, or at "HH:MM" (today, or tomorrow if that has passed) or
    "YYYY-MM-DD HH:MM", in Indian time."""
    now = now or datetime.now(TZ)
    if minutes not in (None, ""):
        m = float(minutes)
        if not 0 < m <= 60 * 24 * 365:
            raise ValueError("minutes must be between 0 and a year")
        return now + timedelta(minutes=m)
    text = str(at or "").strip().lower().replace(".", ":")
    clock = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text)  # 18:30, 6 pm, 6:15 am
    if clock and (clock.group(2) or clock.group(3)):
        h, mnt, ampm = int(clock.group(1)), int(clock.group(2) or 0), clock.group(3)
        if ampm == "pm" and h < 12:
            h += 12
        elif ampm == "am" and h == 12:
            h = 0
        if not (h < 24 and mnt < 60):
            raise ValueError(f"'{at}' is not a time of day")
        due = now.replace(hour=h, minute=mnt, second=0, microsecond=0)
        return due if due > now else due + timedelta(days=1)
    try:
        return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
    except ValueError:
        raise ValueError("give minutes from now, or a time like 18:30, 6 pm or 2026-12-25 09:00") from None


def spoken_time(due: datetime) -> str:
    return due.astimezone(TZ).strftime("%I:%M %p on %d %b").lstrip("0")
