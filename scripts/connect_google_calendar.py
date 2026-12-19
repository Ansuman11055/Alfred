"""One-time: sign in to Google so Alfred can read (only read) your calendar and Gmail.

    uv run python scripts/connect_google_calendar.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.digest import google_calendar

google_calendar.connect()
events = google_calendar.events_today()
print(f"Connected. {len(events or [])} event(s) today:")
for e in events or []:
    print(f"  {e['start']}  {e['title']}")
from core.tools.mail import unread_count  # noqa: E402
print(f"Gmail: {unread_count()} unread in the inbox.")
