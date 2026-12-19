"""weather: current conditions and today's forecast for any place, from Open-Meteo (free, no key).

Faster and more reliable than web_search for weather; reuses the morning brief's weather()."""
import json
from typing import Any

import httpx
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from core.digest.morning_brief import settings, weather

GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"


def pick(results: list[dict], hints: list[str]) -> dict | None:
    """Best geocoding match: the first whose region/country contains every hint
    ("Mandi, Himachal Pradesh" -> Mandi in Himachal, not Mandi in South Sudan)."""
    for r in results:
        where = f"{r.get('admin1', '')} {r.get('admin2', '')} {r.get('country', '')}".lower()
        if all(h.lower() in where for h in hints):
            return r
    return results[0] if results else None


def locate(place: str) -> dict | None:
    name, *hints = [p.strip() for p in place.split(",") if p.strip()] or [""]
    r = httpx.get(GEOCODE, params={"name": name, "count": 10}, timeout=10)
    r.raise_for_status()
    hit = pick(r.json().get("results", []), hints)
    if hit is None:
        return None
    label = ", ".join(x for x in (hit["name"], hit.get("admin1"), hit.get("country")) if x)
    return {"name": label, "latitude": hit["latitude"], "longitude": hit["longitude"],
            "timezone": hit.get("timezone", "auto")}


@ToolRegistry.register("weather")
class WeatherTool(BaseTool):
    is_local = False  # network data; its output gets OpenJarvis's injection scan

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="weather",
            description=("Current weather and today's forecast (temperature, conditions, chance "
                         "of rain) for a place. Use for any weather question instead of "
                         "web_search. Leave place empty for the user's home town."),
            parameters={"type": "object", "properties": {
                "place": {"type": "string",
                          "description": "City, optionally with state or country, e.g. 'Delhi' "
                                         "or 'Shimla, Himachal Pradesh'."}}},
            category="digest",
            timeout_seconds=30,
        )

    def execute(self, **params: Any) -> ToolResult:
        place = str(params.get("place") or "").strip()
        try:
            loc = locate(place) if place else settings()["location"]
            if loc is None:
                return ToolResult(tool_name="weather", success=False,
                                  content=f"No place called '{place}' was found.")
            return ToolResult(tool_name="weather", content=json.dumps(weather(loc)))
        except httpx.HTTPError as exc:
            return ToolResult(tool_name="weather", success=False,
                              content=f"The weather service is unavailable ({type(exc).__name__}).")
