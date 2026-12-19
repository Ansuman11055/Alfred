"""Scheduled routines (PRD FR-13): which routine in vault/routines.toml should start now. Read
straight from the file, so the voice daemon needs none of the server's tool imports."""
import shutil
import tomllib
from datetime import datetime, timedelta
from pathlib import Path

from shared.vault import vault_dir

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WINDOW = timedelta(minutes=3)  # start within 3 min of the time (Alfred may be busy at :00)


def due(routines: dict, now: datetime, ran: set[tuple[str, str]]) -> list[str]:
    """Routines whose `at` time has just passed today (on one of their `days`) and that have not
    run today. `ran` holds (name, date) pairs and is updated by the caller."""
    out = []
    for name, r in routines.items():
        at, days = r.get("at"), [d.lower()[:3] for d in r.get("days", DAYS)]
        if not at or DAYS[now.weekday()] not in days or (name, f"{now:%Y-%m-%d}") in ran:
            continue
        h, m = (int(x) for x in str(at).split(":"))
        start = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if start <= now < start + WINDOW:
            out.append(name)
    return out


def load() -> dict:
    path = vault_dir() / "routines.toml"
    if not path.exists():  # first run: the defaults, as the run_routine tool would copy them
        default = Path(__file__).resolve().parents[1] / "core" / "config" / "routines_default.toml"
        if default.exists():
            shutil.copyfile(default, path)
    try:
        return tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (tomllib.TOMLDecodeError, OSError):
        return {}  # a broken file is reported by list_routines; here it just schedules nothing


BATTERY_WARN = (15, 7)  # percent; each said once per discharge


def battery_due(percent: int, plugged: bool, warned: set[int]) -> int | None:
    """The warning level to say now, if any. Plugging in resets them (clears `warned`)."""
    if plugged:
        warned.clear()
        return None
    due = [w for w in BATTERY_WARN if percent <= w and w not in warned]
    if not due:
        return None
    warned.update(due)  # one announcement even if both levels were crossed while away
    return min(due)
