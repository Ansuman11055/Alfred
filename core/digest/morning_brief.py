"""Morning brief: weather (Open-Meteo), headlines (RSS), today's calendar, written as Alfred.

    uv run python -m core.digest.morning_brief          # prints the brief, saves vault/briefs/
Also exposed to Alfred as the `morning_brief` tool. FSRS due cards join in Phase 3.
"""
import json
import os
import tomllib
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from shared.vault import vault_dir

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
OLLAMA = "http://127.0.0.1:11434"

# WMO weather codes used by Open-Meteo, grouped.
WMO = {0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog",
       48: "freezing fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
       61: "light rain", 63: "rain", 65: "heavy rain", 71: "light snow", 73: "snow",
       75: "heavy snow", 80: "rain showers", 81: "rain showers", 82: "violent rain showers",
       95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail"}


from shared.vault import settings  # noqa: E402  re-exported: callers import it from here


def weather(loc: dict) -> dict:
    r = httpx.get("https://api.open-meteo.com/v1/forecast", timeout=15, params={
        "latitude": loc["latitude"], "longitude": loc["longitude"], "timezone": loc["timezone"],
        "current": "temperature_2m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
        "forecast_days": 1})
    r.raise_for_status()
    d = r.json()
    return {"place": loc["name"], "now_c": d["current"]["temperature_2m"],
            "now": WMO.get(d["current"]["weather_code"], "unknown"),
            "max_c": d["daily"]["temperature_2m_max"][0], "min_c": d["daily"]["temperature_2m_min"][0],
            "rain_chance_pct": d["daily"]["precipitation_probability_max"][0],
            "today": WMO.get(d["daily"]["weather_code"][0], "unknown"),
            "source": "Open-Meteo (CC BY 4.0)"}


def headlines(feeds: list[dict], per_feed: int) -> list[dict]:
    out = []
    with httpx.Client(timeout=15, follow_redirects=True) as c:
        for f in feeds:
            try:
                root = ET.fromstring(c.get(f["url"]).content)
            except (httpx.HTTPError, ET.ParseError):
                continue  # one dead feed must not sink the brief
            for item in root.iter("item"):
                if len([h for h in out if h["section"] == f["label"]]) >= per_feed:
                    break
                out.append({"section": f["label"], "title": (item.findtext("title") or "").strip()})
    return out


def gather() -> dict:
    s = settings()
    loc = s["location"]
    facts: dict = {"date": datetime.now(ZoneInfo(loc["timezone"] or "UTC")).strftime("%A %d %B %Y")}
    for key, fn in (("weather", lambda: weather(loc)),
                    ("headlines", lambda: headlines(s["brief"]["feeds"], s["brief"]["per_feed"]))):
        try:
            facts[key] = fn()
        except httpx.HTTPError as exc:
            facts[key] = f"unavailable ({type(exc).__name__})"
    try:
        from core.digest.google_calendar import events_today
        events = events_today(loc["timezone"])
        facts["calendar"] = events if events is not None else "not connected"
    except Exception as exc:  # noqa: BLE001 - an expired token must not sink the brief
        facts["calendar"] = f"unavailable ({type(exc).__name__})"
    from shared.cards import due_count
    facts["revision_cards_due"] = due_count()  # FR-5
    from core.tools.mail import unread_count
    facts["unread_mail_last_24h"] = unread_count()  # FR-14; None when Gmail isn't connected
    return facts


def compose(facts: dict) -> str:
    oj = tomllib.loads((CONFIG_DIR / "openjarvis.toml").read_text(encoding="utf-8"))
    prompt = ("Write my spoken morning brief from these facts, as Alfred. Under 150 words, plain "
              "sentences, no markdown, no lists, no URLs. Order: greeting with the date, weather, "
              "today's calendar (if not connected, skip it silently), then the most important "
              "headlines, then how many revision cards are due (skip it if none), then unread email from the last day (skip if null or zero). Write numbers and units as words. Facts:\n"
              + json.dumps(facts, ensure_ascii=False))
    r = httpx.post(f"{OLLAMA}/api/chat", timeout=300, json={
        "model": oj["intelligence"]["default_model"], "stream": False, "think": False,
        "options": {"num_ctx": int(os.environ.get("JARVIS_NUM_CTX", "16384"))},
        "messages": [{"role": "system", "content": oj["agent"]["default_system_prompt"]},
                     {"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


def run() -> tuple[str, dict]:
    facts = gather()
    brief = compose(facts)
    out = vault_dir() / "briefs"
    out.mkdir(exist_ok=True)
    (out / f"{datetime.now():%Y-%m-%d}.md").write_text(
        brief + "\n\n<!-- facts -->\n" + json.dumps(facts, indent=2, ensure_ascii=False),
        encoding="utf-8")
    return brief, facts


if __name__ == "__main__":
    text, used = run()
    print(text)
    print("\n--- sources:", json.dumps(used, ensure_ascii=False)[:1500])
