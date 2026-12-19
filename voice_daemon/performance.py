"""Performance mode (experimental): "Alfred, performance mode" frees RAM and the GPU for heavy
work. The HUD (its Edge wallpaper) stops, the language model leaves the GPU and is unloaded
again soon after each use; voice keeps listening. "Normal mode" brings the HUD back.
start_alfred.ps1 clears the flag, so a restart is always normal mode."""
import json
import logging
import re
import shutil
import subprocess
from pathlib import Path

import httpx
from psutil import NoSuchProcess, Process

from shared.vault import PERF_FLAG, vault_dir

log = logging.getLogger("alfred.voice.perf")
ROOT = Path(__file__).resolve().parents[1]
OLLAMA = "http://127.0.0.1:11434"

PERF_OFF = re.compile(r"\bnormal\s*mode\b|\b(performance|game)\s*mode\s*off\b", re.IGNORECASE)
PERF_ON = re.compile(r"\b(performance|game)\s*mode\b|\bi need the (pc|computer|gpu)\b", re.IGNORECASE)


def wanted(text: str) -> bool | None:
    """True = turn it on, False = off, None = not about performance mode."""
    if PERF_OFF.search(text):
        return False
    return True if PERF_ON.search(text) else None


def _pids() -> dict:
    try:
        return json.loads((vault_dir() / "alfred_pids.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_pids(pids: dict) -> None:
    (vault_dir() / "alfred_pids.json").write_text(json.dumps(pids), encoding="ascii")


def hud_off() -> None:
    pids = _pids()
    try:
        root = Process(pids.pop("hud"))
        for p in [*root.children(recursive=True), root]:
            p.kill()
    except (KeyError, NoSuchProcess):
        pass
    _save_pids(pids)
    from hud.wallpaper import refresh_wallpaper
    refresh_wallpaper()


def hud_on() -> None:
    pids = _pids()
    try:
        if Process(pids["hud"]).is_running():
            return
    except (KeyError, NoSuchProcess):
        pass
    logs = vault_dir() / "logs"
    with open(logs / "hud.out.log", "ab") as out, open(logs / "hud.err.log", "ab") as err:
        p = subprocess.Popen([shutil.which("uv") or "uv", "run", "python", "-m", "hud.service"], cwd=ROOT,
                             stdout=out, stderr=err, creationflags=subprocess.CREATE_NO_WINDOW)
    pids["hud"] = p.pid  # stop_alfred.ps1 and the kill phrase find it here
    _save_pids(pids)


def unload_models() -> None:
    try:
        for m in httpx.get(f"{OLLAMA}/api/ps", timeout=5).json().get("models", []):
            httpx.post(f"{OLLAMA}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=30)
    except httpx.HTTPError as exc:
        log.warning("could not unload the model: %s", exc)


def set_mode(on: bool) -> None:
    if on:
        PERF_FLAG.touch()
        hud_off()
        unload_models()
    else:
        PERF_FLAG.unlink(missing_ok=True)
        hud_on()
    log.info("performance mode %s", "on" if on else "off")
