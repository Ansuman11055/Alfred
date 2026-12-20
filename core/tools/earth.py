"""earth: the Earth view on the HUD (from the 2026-12-20 "Earth plugin" reel). A 3D globe that can
switch to satellite imagery, fly to a place, show recent earthquakes around it (USGS, free, no
key) and the weather there (Open-Meteo, free). The tool writes vault/hud/earth.json; the HUD
draws it. Nothing is sent but the place name and coordinates."""
import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from shared.vault import vault_dir

STATE = vault_dir() / "hud" / "earth.json"
USGS = "https://earthquake.usgs.gov/fdsnws/event/1/query"
ACTIONS = ("show", "close", "satellite", "globe", "fly_to", "earthquakes", "zoom_in", "zoom_out")


def read() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write(state: dict) -> dict:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    state["at"] = time.time()
    STATE.write_text(json.dumps(state), encoding="utf-8")
    return state


def is_open() -> bool:
    return bool(read().get("open"))


def quakes(lat: float, lon: float, days: int = 30, radius_km: int = 500, min_mag: float = 2.5) -> list[dict]:
    """Recent earthquakes around a point, strongest first (at most 20)."""
    start = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    r = httpx.get(USGS, timeout=20, params={
        "format": "geojson", "latitude": lat, "longitude": lon, "maxradiuskm": radius_km,
        "starttime": start, "minmagnitude": min_mag, "orderby": "magnitude", "limit": 20})
    r.raise_for_status()
    out = []
    for f in r.json().get("features", []):
        p, (qlon, qlat, depth) = f["properties"], f["geometry"]["coordinates"][:3]
        out.append({"mag": p.get("mag"), "place": p.get("place") or "", "lat": qlat, "lon": qlon, "depth_km": depth,
                    "when": datetime.fromtimestamp(p["time"] / 1000, timezone.utc).strftime("%d %b")})
    return out


def quake_summary(qs: list[dict], where: str, days: int, radius_km: int) -> str:
    if not qs:
        return f"No earthquakes of magnitude 2.5 or more within {radius_km} km of {where} in the last {days} days."
    top = qs[0]
    return (f"{len(qs)} earthquake{'s' if len(qs) > 1 else ''} of magnitude 2.5+ within {radius_km} km of {where} "
            f"in the last {days} days. Strongest: magnitude {top['mag']:.1f}, {top['place']}, on {top['when']}.")


def place_of(name: str | None, state: dict) -> dict | None:
    """A named place (geocoded), else the place on screen, else the user's home town."""
    from core.tools.weather import locate
    if name:
        return locate(name)
    if state.get("center"):
        return state["center"]
    from core.digest.morning_brief import settings
    loc = settings().get("location", {})
    return {"name": loc.get("name", "home"), "latitude": loc.get("latitude", 0), "longitude": loc.get("longitude", 0),
            "timezone": loc.get("timezone", "auto")} if loc else None


@ToolRegistry.register("earth")
class EarthTool(BaseTool):
    is_local = False  # network data: its output gets OpenJarvis's injection scan

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="earth",
            description=("The Earth view on the HUD. action: 'show' (open the globe), 'close', 'satellite' "
                         "(real satellite imagery), 'globe' (stylised view), 'fly_to' (zoom to place, with its "
                         "weather), 'earthquakes' (recent quakes near place, or the place on screen; marks them "
                         "and returns a summary to say), 'zoom_in', 'zoom_out'. Use for 'show me the earth', "
                         "'show me Kyushu', 'any earthquakes in this area?'."),
            parameters={"type": "object", "required": ["action"], "properties": {
                "action": {"type": "string", "enum": list(ACTIONS)},
                "place": {"type": "string", "description": "e.g. 'Kyushu, Japan' or 'Perth'"},
                "days": {"type": "integer", "description": "Earthquakes: how far back, default 30"}}},
            category="digest", timeout_seconds=30)

    def execute(self, **p: Any) -> ToolResult:
        action = str(p.get("action") or "show")
        s = read()
        if action == "close":
            s.pop("quakes", None)
            write({**s, "open": False})
            return ToolResult(tool_name="earth", content="Earth view closed.")
        s.setdefault("view", "globe")
        s.setdefault("zoom", 1.0)
        s["open"] = True
        if action in ("satellite", "globe"):
            s["view"] = action
            write(s)
            return ToolResult(tool_name="earth", content=f"{'Satellite' if action == 'satellite' else 'Globe'} view is on.")
        if action in ("zoom_in", "zoom_out"):
            s["zoom"] = max(1.0, min(6.0, s["zoom"] * (1.6 if action == "zoom_in" else 1 / 1.6)))
            write(s)
            return ToolResult(tool_name="earth", content="Zoomed in." if action == "zoom_in" else "Zoomed out.")
        if action == "show" and not p.get("place"):
            write(s)
            return ToolResult(tool_name="earth", content="The Earth is on the HUD. It can switch to satellite view, "
                              "zoom to a place, or show recent earthquakes.")
        try:
            loc = place_of(str(p.get("place") or "").strip() or None, s)
            if loc is None:
                return ToolResult(tool_name="earth", success=False, content=f"Couldn't find '{p.get('place')}'.")
            center = {k: loc[k] for k in ("name", "latitude", "longitude")} | {"timezone": loc.get("timezone", "auto")}
            if action in ("fly_to", "show") or p.get("place"):
                s["center"], s["zoom"] = center, max(s["zoom"], 1.8)
                from core.digest.morning_brief import weather
                try:
                    w = weather(center)
                    s["weather"] = {k: w[k] for k in ("place", "now_c", "now", "max_c", "min_c", "rain_chance_pct")}
                except (httpx.HTTPError, KeyError, ValueError):
                    s["weather"] = None
            if action == "earthquakes":
                days = int(p.get("days") or 30)
                qs = quakes(center["latitude"], center["longitude"], days)
                s["quakes"], s["center"] = qs, s.get("center") or center
                write(s)
                return ToolResult(tool_name="earth", content=quake_summary(qs, center["name"].split(",")[0], days, 500))
        except httpx.HTTPError as exc:
            write(s)
            return ToolResult(tool_name="earth", success=False, content=f"The map data didn't load ({type(exc).__name__}).")
        write(s)
        w = s.get("weather")
        said = f"Showing {center['name']}."
        if w:
            said += f" It's {round(w['now_c'])} degrees and {w['now']} there, high {round(w['max_c'])}, low {round(w['min_c'])}."
        return ToolResult(tool_name="earth", content=said)
