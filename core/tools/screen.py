"""screen_look (PRD FR-16): screenshot the focused window (or the whole screen) in memory and ask
the local model about it. Nothing is saved to disk or sent off this PC; the gateway always asks
first, and the HUD shows a red EYE while the picture is taken."""
import base64
import ctypes
import io
import os
from typing import Any

import httpx
import win32gui
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec
from PIL import ImageGrab

from voice_daemon.bus import BusClient

OLLAMA = "http://127.0.0.1:11434/api/chat"
MODEL = "gemma4:e4b"
WIDTH = 1280  # enough to read UI text; keeps the image cheap for the model
_bus = BusClient()


def window_box() -> tuple[int, int, int, int] | None:
    """The focused window in physical pixels, or None for the whole screen."""
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd or not win32gui.GetWindowText(hwnd):  # desktop, HUD or nothing focused
        return None
    ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # per-monitor v2
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    return (left, top, right, bottom) if right - left > 200 and bottom - top > 150 else None


def capture(whole_screen: bool) -> bytes:
    box = None if whole_screen else window_box()
    shot = ImageGrab.grab()  # the primary screen, physical pixels
    if box:
        shot = shot.crop((max(box[0], 0), max(box[1], 0), min(box[2], shot.width), min(box[3], shot.height)))
    if shot.width > WIDTH:
        shot = shot.resize((WIDTH, round(shot.height * WIDTH / shot.width)))
    buf = io.BytesIO()
    shot.convert("RGB").save(buf, "PNG")
    return buf.getvalue()


@ToolRegistry.register("screen_look")
class ScreenLookTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="screen_look",
            description=("Look at the user's screen and answer a question about it, e.g. 'what is "
                         "this error?' or 'read me this table'. Looks at the focused window unless "
                         "whole_screen is true. The user is always asked first."),
            parameters={"type": "object", "properties": {
                "question": {"type": "string", "description": "What to find out from the screen."},
                "whole_screen": {"type": "boolean", "description": "Whole screen, not just the focused window."}},
                "required": ["question"]},
            category="desktop",
            timeout_seconds=120,
        )

    def execute(self, **params: Any) -> ToolResult:
        question = str(params.get("question") or "Describe what is on the screen.")
        _bus.publish("voice", {"event_type": "state", "state": "looking"})  # red EYE until answered
        try:
            png = capture(bool(params.get("whole_screen")))
            r = httpx.post(OLLAMA, timeout=110, json={
                "model": MODEL, "stream": False, "think": False,
                "options": {"num_ctx": int(os.environ.get("JARVIS_NUM_CTX", "16384"))},  # same as the brain: no reload
                "messages": [{"role": "user", "content": f"This is a screenshot of my screen. {question} "
                              "Answer briefly and plainly.", "images": [base64.b64encode(png).decode()]}]})
            r.raise_for_status()
            answer = r.json()["message"]["content"].strip()
        except (httpx.HTTPError, KeyError, ValueError, OSError) as exc:
            return ToolResult(tool_name="screen_look", success=False, content=f"Couldn't read the screen: {exc}")
        finally:
            _bus.publish("voice", {"event_type": "state", "state": "thinking"})
        return ToolResult(tool_name="screen_look", success=True, content=answer or "Nothing readable on screen.")
