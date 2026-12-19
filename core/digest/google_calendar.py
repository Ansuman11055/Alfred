"""Read-only Google Calendar (morning brief) and read-only Gmail (FR-14), one sign-in.

Asks Google for calendar.readonly, gmail.readonly and calendar.app.created ONLY (OpenJarvis's own Google connector requests Gmail
modify, full calendar write, Drive and Contacts; Alfred doesn't need any of that).
Client file and token live in the vault and are on the gateway's hard denylist.
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from shared.vault import tz_name, vault_dir

GMAIL = "https://www.googleapis.com/auth/gmail.readonly"
# Only calendars this app made: Alfred writes to its own "Alfred" calendar, never to the user's.
APP_CALENDAR = "https://www.googleapis.com/auth/calendar.app.created"
SCOPES = ["https://www.googleapis.com/auth/calendar.readonly", GMAIL, APP_CALENDAR]
API = "https://www.googleapis.com/calendar/v3"
ALFRED_CAL_FILE = vault_dir() / "alfred_calendar_id.txt"
CLIENT_FILE = vault_dir() / "google_client.json"
TOKEN_FILE = vault_dir() / "google_token.json"


def connect() -> None:
    """One-time browser sign-in (scripts/connect_google_calendar.py)."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    if not CLIENT_FILE.exists():
        raise FileNotFoundError(f"Save the downloaded OAuth client JSON as {CLIENT_FILE}")
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), SCOPES)
    creds = flow.run_local_server(host="localhost", port=0, open_browser=True)
    TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")


def _creds() -> Credentials | None:
    if not TOKEN_FILE.exists():
        return None
    # The token's own scopes, not SCOPES: an older calendar-only token must keep working.
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return creds if creds.valid else None


def events_today(tz: str | None = None) -> list[dict] | None:
    """Today's events as [{"start": "09:30", "title": "..."}], or None if not connected."""
    creds = _creds()
    if creds is None:
        return None
    zone = ZoneInfo(tz or tz_name())
    day = datetime.now(zone).date()
    start = datetime.combine(day, time.min, zone)
    r = httpx.get(
        "https://www.googleapis.com/calendar/v3/calendars/primary/events",
        params={"timeMin": start.isoformat(), "timeMax": (start + timedelta(days=1)).isoformat(),
                "singleEvents": "true", "orderBy": "startTime", "maxResults": 20},
        headers={"Authorization": f"Bearer {creds.token}"}, timeout=15)
    r.raise_for_status()
    out = []
    for e in r.json().get("items", []):
        s = e.get("start", {})
        when = (datetime.fromisoformat(s["dateTime"]).astimezone(zone).strftime("%H:%M")
                if "dateTime" in s else "all day")
        out.append({"start": when, "title": e.get("summary", "(no title)")})
    return out


def _auth(scope: str) -> dict:
    creds = _creds()
    if creds is None or not creds.has_scopes([scope]):
        raise PermissionError("Google isn't connected for this. The user runs: "
                              "uv run python scripts/connect_google_calendar.py")
    return {"Authorization": f"Bearer {creds.token}"}


def alfred_calendar(tz: str | None = None) -> str:
    """Id of the "Alfred" calendar, made on first use (and again if the user deleted it)."""
    headers = _auth(APP_CALENDAR)
    if ALFRED_CAL_FILE.exists():
        cal = ALFRED_CAL_FILE.read_text(encoding="utf-8").strip()
        if httpx.get(f"{API}/calendars/{cal}", headers=headers, timeout=15).status_code == 200:
            return cal
    r = httpx.post(f"{API}/calendars", headers=headers, timeout=15,
                   json={"summary": "Alfred", "description": "Events and reminders added by Alfred.", "timeZone": tz or tz_name()})
    r.raise_for_status()
    ALFRED_CAL_FILE.write_text(r.json()["id"], encoding="utf-8")
    return r.json()["id"]


def add_event(title: str, start: datetime, minutes: int = 30, remind_before: int = 10,
              notes: str = "") -> str:
    """Put an event on the Alfred calendar with a phone/desktop pop-up reminder; returns its link."""
    end = start + timedelta(minutes=max(minutes, 5))
    body = {"summary": title, "description": notes,
            "start": {"dateTime": start.isoformat()}, "end": {"dateTime": end.isoformat()},
            "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": max(remind_before, 0)}]}}
    r = httpx.post(f"{API}/calendars/{alfred_calendar()}/events", headers=_auth(APP_CALENDAR), json=body, timeout=15)
    r.raise_for_status()
    return r.json().get("htmlLink", "")
