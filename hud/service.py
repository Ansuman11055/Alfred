"""Alfred's HUD: serves hud/web, streams live data to it, and shows it as the desktop wallpaper.

    uv run python -m hud.service        (start_alfred.ps1 starts it; it is one of Alfred's parts)

It lives and dies with Alfred: the Edge window that draws the wallpaper is put in a Windows job
object that is killed the moment this process ends, however it ends (stop_alfred, the kill
switch, a crash), and this process also exits if Alfred's server stays down for 30 s."""
import asyncio
import contextlib
import json
import logging
import subprocess
import threading
import time
import winreg
from pathlib import Path

import httpx
import uvicorn
import win32api
import win32con
import win32gui
import win32job
import win32process
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from hud import telemetry, wallpaper
from shared.bus import connect_bus
from shared.vault import vault_dir

log = logging.getLogger("alfred.hud")
HERE = Path(__file__).parent
PORT = 8770
ALFRED_HEALTH = "http://127.0.0.1:8000/health"
TITLE = "ALFRED OS"

snapshot: dict = {"state": "standby", "wakes": 0, "latency": [], "agents_working": []}
lock = threading.Lock()


def put(key: str, value) -> None:
    with lock:
        snapshot[key] = value


# ---- data -----------------------------------------------------------------------------------

def collect_forever() -> None:
    due = dict.fromkeys(telemetry.COLLECTORS, 0.0)
    while True:
        now = time.monotonic()
        for name, (fn, every) in telemetry.COLLECTORS.items():
            if now >= due[name]:
                due[name] = now + every
                try:
                    put(name, fn())
                except Exception:
                    log.exception("collector %s failed", name)
                    put(name, None)
        with lock:  # agents that used a tool in the last 15 s light up, plus ALFRED while busy
            recent = [a["agent"] for a in snapshot.get("activity") or [] if time.time() - a["epoch"] < 15]
            busy = ["ALFRED"] if snapshot["state"] in ("listening", "thinking", "speaking") else []
            snapshot["agents_working"] = sorted(set(recent + busy))
        time.sleep(0.5)


async def follow_bus() -> None:
    """Alfred's state, wakes and reply latency come from the voice daemon over the bus."""
    while True:
        try:
            conn = await connect_bus()
            await conn.send(json.dumps({"op": "sub", "topics": ["voice"]}))
            async for raw in conn:
                data = json.loads(raw).get("data") or {}
                kind = data.get("event_type")
                if kind == "state":
                    put("state", str(data.get("state", "standby")).lower())
                elif kind in ("wake", "double_clap"):
                    with lock:
                        snapshot["wakes"] += 1
                elif kind == "latency":
                    with lock:
                        snapshot["latency"] = (snapshot["latency"] + [round(float(data["seconds"]), 2)])[-30:]
        except Exception:  # noqa: BLE001 - the bus restarts with Alfred; keep retrying
            await asyncio.sleep(3)


# ---- web ------------------------------------------------------------------------------------

app = FastAPI()


@app.middleware("http")
async def no_cache(request, call_next):
    """The wallpaper browser must never show an old copy of the HUD after an update."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/events")
async def events():
    async def stream():
        while True:
            with lock:
                body = telemetry.dumps(snapshot)
            yield f"data: {body}\n\n"
            await asyncio.sleep(1)
    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/cad/{name}")
def cad_preview(name: str):
    """Drawing previews for the CAD viewer: only .svg files directly inside ~/CAD_Projects."""
    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    from cad import PROJECTS
    path = (PROJECTS / name).resolve()
    if path.suffix != ".svg" or path.parent != PROJECTS.resolve() or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="image/svg+xml")


app.mount("/", StaticFiles(directory=HERE / "web", html=True), name="web")


# ---- the wallpaper window ---------------------------------------------------------------------

def edge_path() -> str:
    return winreg.QueryValue(winreg.HKEY_LOCAL_MACHINE,
                             r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe")


def kill_with_me() -> int:
    """A job object that kills everything in it when this process exits, however it exits."""
    job = win32job.CreateJobObject(None, "")
    info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
    return job


def find_window(pid: int, timeout: float = 20) -> int | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        hits: list[int] = []
        win32gui.EnumWindows(lambda hwnd, found: found.append(hwnd) if (
            win32gui.IsWindowVisible(hwnd) and TITLE in win32gui.GetWindowText(hwnd)
            and win32process.GetWindowThreadProcessId(hwnd)[1] == pid) else None, hits)
        if hits:
            return hits[0]
        time.sleep(0.25)
    return None


def show_wallpaper(job) -> subprocess.Popen:
    w, h = wallpaper.screen_size()
    edge = subprocess.Popen([
        # Kiosk full screen: no title bar and no "exit full screen" bubble (an --app window draws
        # its own title bar; --start-fullscreen shows the bubble).
        edge_path(), "--kiosk", f"http://127.0.0.1:{PORT}/", "--edge-kiosk-type=fullscreen",
        f"--user-data-dir={vault_dir() / 'hud' / 'edge-profile'}",
        "--edge-skip-compat-layer-relaunch",  # keep this process as the browser, so the job holds it
        "--no-first-run", "--hide-crash-restore-bubble", "--disable-sync", "--no-default-browser-check",
        "--window-position=0,0", f"--window-size={w},{h}",
        # behind the icons Edge would think it is hidden and stop animating
        "--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows",
        "--disable-renderer-backgrounding"])
    handle = win32api.OpenProcess(win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE, False, edge.pid)
    win32job.AssignProcessToJobObject(job, handle)
    hwnd = find_window(edge.pid)
    if hwnd is None:
        raise RuntimeError("the HUD window did not appear")
    log.info("wallpaper attached via %s", wallpaper.attach(hwnd))
    return edge


def alfred_up() -> bool:
    try:
        return httpx.get(ALFRED_HEALTH, timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


def main() -> None:
    """--no-wallpaper: only serve the page (http://127.0.0.1:8770), for trying layout changes."""
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per poll would flood the log
    wallpaper.dpi_aware()
    threading.Thread(target=collect_forever, daemon=True).start()
    threading.Thread(target=lambda: asyncio.run(follow_bus()), daemon=True).start()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)
    if "--no-wallpaper" in sys.argv:
        while True:
            time.sleep(3600)
    job = kill_with_me()
    edge, down_since = None, None
    try:
        while True:
            if edge is None or edge.poll() is not None:  # first start, or the window was closed
                edge = show_wallpaper(job)
            down_since = None if alfred_up() else (down_since or time.monotonic())
            if down_since and time.monotonic() - down_since > 30:
                log.info("Alfred's server is gone; closing the HUD")
                return
            time.sleep(2)
    finally:
        with contextlib.suppress(Exception):
            edge and edge.kill()
        wallpaper.refresh_wallpaper()


if __name__ == "__main__":
    main()
