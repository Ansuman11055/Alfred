"""What the HUD shows, and where each piece comes from. Every collector returns plain JSON-able data
or None when the source is unavailable (the page then shows "—"; the HUD never invents numbers).

Adding a feature to the HUD: write a collector here, list it in COLLECTORS with how often it runs,
and add a panel for it in hud/web/config.json + hud/web/app.js."""
import json
import subprocess
import time
from pathlib import Path
from datetime import datetime

import httpx
import psutil

from shared import reminders
from shared.vault import address, local_tz, vault_dir

TZ = local_tz()
OLLAMA = "http://127.0.0.1:11434"


def gpu() -> dict | None:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total,temperature.gpu,utilization.gpu",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5, check=False,
            creationflags=subprocess.CREATE_NO_WINDOW).stdout
        used, total, temp, util = (float(v) for v in out.strip().splitlines()[0].split(","))
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None
    return {"vram_used": round(used / 1024, 1), "vram_total": round(total / 1024, 1),
            "temp": int(temp), "util": int(util)}


def ram() -> dict:
    m = psutil.virtual_memory()
    return {"used": round((m.total - m.available) / 2**30, 1), "total": round(m.total / 2**30, 1)}


def battery() -> dict | None:
    b = psutil.sensors_battery()
    return None if b is None else {"percent": round(b.percent), "plugged": bool(b.power_plugged)}


def task_list() -> list[dict]:
    """The newest background tasks for the TASKS panel (#62)."""
    from shared import tasks
    return [{"t": time.strftime("%H:%M", time.localtime(t["started"])), "text": t["text"], "status": t["status"]}
            for t in reversed(tasks.load()[-5:])]


def cards() -> dict:
    """Revision cards due now and the first two questions (FR-5)."""
    from shared.cards import due
    rows = due(limit=50)
    return {"due": len(rows), "next": [{"topic": t, "q": f} for _, t, f, _ in rows[:2]]}


def mail() -> int | None:
    from core.tools.mail import unread_count
    return unread_count()


def model() -> dict | None:
    try:
        loaded = httpx.get(f"{OLLAMA}/api/ps", timeout=3).json().get("models", [])
    except (httpx.HTTPError, ValueError):
        return None
    return {"name": loaded[0]["name"] if loaded else None, "loaded": bool(loaded)}


def trust() -> str | None:
    try:
        from core.security.policy import Policy
        return Policy().active().level
    except Exception:  # noqa: BLE001 - a broken policy file must not take the HUD down
        return None


def uptime() -> int | None:
    pid_file = vault_dir() / "alfred_pids.json"
    return int(time.time() - pid_file.stat().st_ctime) if pid_file.exists() else None


AGENT_OF_RULE = {"SCOUT": "SCOUT", "FILE_OPS": "ALFRED", "DESKTOP": "ALFRED", "ALFRED": "ALFRED"}


def agent_of(tool: str) -> str:
    """Which HUD agent node a tool belongs to."""
    if tool == "memory_manage":
        return "MEMORY"
    from core.security.gateway import RULES
    rule = RULES.get(tool)
    return AGENT_OF_RULE.get(rule.agent, "ALFRED") if rule else "ALFRED"


KIND = {"allowed": "ok", "approved": "ok", "denied": "err", "rejected": "err"}


def activity(n: int = 14) -> list[dict]:
    """Recent tool calls from the gateway's audit log, newest first."""
    from core.security.audit import AuditLog
    rows = []
    for ts, _level, tool, target, decision, decided_by in AuditLog(vault_dir() / "audit.db").recent(n):
        when = datetime.fromisoformat(ts).astimezone(TZ)
        rows.append({"t": f"{when:%H:%M:%S}", "epoch": when.timestamp(), "agent": agent_of(tool),
                     "text": f"{tool} {target or ''}".strip()[:70], "kind": KIND.get(decision, "ok"),
                     "by": decided_by})
    return rows


def approvals() -> list[dict]:
    from openjarvis.tools.approval_store import ApprovalStore

    from voice_daemon.approvals import question
    store = ApprovalStore()
    try:
        return [{"q": question(a.payload.get("tool_name", ""), str(a.payload.get("target_resource", "")))
                 .removeprefix("Sir, may I ").removesuffix(" Say approve or deny.")}
                for a in store.list_pending()]
    finally:
        store.close()


def upcoming() -> list[dict]:
    """Reminders still to come (today first)."""
    return [{"t": f"{due.astimezone(TZ):%H:%M}", "day": f"{due.astimezone(TZ):%d %b}", "text": text}
            for _, due, text in reminders.pending()[:6]]


def schedule() -> list[dict] | None:
    try:
        from core.digest.google_calendar import events_today
        events = events_today()
    except Exception:  # noqa: BLE001 - offline or not signed in: the panel shows "—"
        return None
    return None if events is None else [{"t": e["start"], "text": e["title"]} for e in events[:6]]


def weather() -> dict | None:
    try:
        from core.digest.morning_brief import settings
        from core.digest.morning_brief import weather as fetch
        w = fetch(settings()["location"])
    except Exception:  # noqa: BLE001
        return None
    return {"place": w["place"].split(",")[0], "now_c": round(w["now_c"]), "now": w["now"],
            "max_c": round(w["max_c"]), "min_c": round(w["min_c"]), "rain": w["rain_chance_pct"]}


def board() -> dict | None:
    """The tutor's whiteboard or plan, for the HUD's viewer (PRD FR-15)."""
    path = vault_dir() / "hud" / "whiteboard.json"
    try:
        b = json.loads(path.read_text(encoding="utf-8"))
        return {"mtime": path.stat().st_mtime, "name": b.get("title", ""), "lines": b.get("lines", [])}
    except (OSError, ValueError):
        return None


def online() -> bool:
    """Internet reachable? Uses Windows' own connectivity check address (the same one the taskbar
    network icon uses), so it adds no new outside contact."""
    try:
        r = httpx.get("http://www.msftconnecttest.com/connecttest.txt", timeout=4)
        return r.status_code == 200 and r.text.startswith("Microsoft Connect Test")
    except httpx.HTTPError:
        return False


def covered() -> bool:
    from hud.wallpaper import covered as is_covered
    try:
        return is_covered()
    except Exception:  # noqa: BLE001
        return False


def earth() -> dict | None:
    """The Earth view's state while it is open (core/tools/earth.py writes it)."""
    try:
        s = json.loads((vault_dir() / "hud" / "earth.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return s if s.get("open") else None


# name: (function, seconds between runs)
COLLECTORS = {
    "online": (online, 10), "ram": (ram, 2), "battery": (battery, 30), "covered": (covered, 2), "activity": (activity, 2), "approvals": (approvals, 2),
    "reminders": (upcoming, 5), "gpu": (gpu, 5), "model": (model, 5), "trust": (trust, 10),
    "uptime": (uptime, 5), "board": (board, 3), "address": (address, 60), "weather": (weather, 1800), "schedule": (schedule, 900),
    "mail": (mail, 300), "cards": (cards, 60), "tasks": (task_list, 3), "earth": (earth, 1),
}


def dumps(snapshot: dict) -> str:
    return json.dumps(snapshot, default=str)
