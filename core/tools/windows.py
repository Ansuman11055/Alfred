"""Window control (PRD FR-11) with the Win32 API: list, focus, arrange and close the visible
top-level windows. Windows are found by a piece of their title. Closing sends a normal close
request (WM_CLOSE), so the app can still offer to save; nothing is ever killed."""
import ctypes
from typing import Any, ClassVar

import win32api
import win32con
import win32gui
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

TITLE = {"type": "string", "description": "Part of the window title, e.g. 'AutoCAD' or 'Chrome'."}
LAYOUTS = ("left", "right", "maximise", "minimise", "restore")
DWMWA_CLOAKED = 14
SHELL_WINDOWS = {"Program Manager", "Windows Input Experience"}
OVERLAY_STYLES = win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE  # overlays, not apps


def cloaked(hwnd: int) -> bool:
    """Windows keeps some 'visible' windows hidden (suspended Settings, overlays): skip them."""
    value = ctypes.c_int(0)
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(value),
                                               ctypes.sizeof(value))
    return value.value != 0


def visible_windows() -> list[tuple[int, str]]:
    found = []

    def add(hwnd, _):
        title = win32gui.GetWindowText(hwnd)
        if (title and title not in SHELL_WINDOWS and win32gui.IsWindowVisible(hwnd)
                and not win32gui.GetWindow(hwnd, win32con.GW_OWNER) and not cloaked(hwnd)
                and not win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & OVERLAY_STYLES):
            found.append((hwnd, title))
    win32gui.EnumWindows(add, None)
    return found


def find(part: str) -> int:
    """The window whose title contains part (case-insensitive). With several (two Chrome
    windows), the one nearest the front: the one the user last used."""
    part = part.strip().lower()
    hits = [h for h, t in visible_windows() if part and part in t.lower()]  # EnumWindows: front first
    if not hits:
        raise LookupError(f"No open window has '{part}' in its title.")
    return hits[0]


def bring_to_front(hwnd: int) -> None:
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    # Windows only lets the foreground app hand over focus; a tap of Alt makes this process
    # count as having had input, which is the documented way around that rule.
    win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
    win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
    win32gui.SetForegroundWindow(hwnd)


def arrange(hwnd: int, layout: str) -> None:
    if layout == "maximise":
        win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
    elif layout == "minimise":
        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
    elif layout == "restore":
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    else:  # left / right half of the monitor the window is on, inside the taskbar
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        monitor = win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST)
        left, top, right, bottom = win32api.GetMonitorInfo(monitor)["Work"]
        half = (right - left) // 2
        x = left if layout == "left" else left + half
        win32gui.MoveWindow(hwnd, x, top, half, bottom - top, True)


def run(tool: str, fn) -> ToolResult:
    try:
        return ToolResult(tool_name=tool, content=fn())
    except (LookupError, ValueError) as exc:
        return ToolResult(tool_name=tool, success=False, content=str(exc))
    except win32gui.error as exc:
        return ToolResult(tool_name=tool, success=False, content=f"Windows refused: {exc.strerror}")


class _WindowTool(BaseTool):
    is_local = True
    name = description = ""
    params: ClassVar[dict] = {}

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name=self.name, description=self.description,
                        parameters={"type": "object", "required": list(self.params),
                                    "properties": self.params},
                        category="desktop", timeout_seconds=15)


@ToolRegistry.register("list_windows")
class ListWindowsTool(_WindowTool):
    name, description = "list_windows", "List the titles of the windows open on screen."

    def execute(self, **p: Any) -> ToolResult:
        return run(self.name, lambda: "\n".join(t for _, t in visible_windows()))


@ToolRegistry.register("focus_window")
class FocusWindowTool(_WindowTool):
    name, params = "focus_window", {"title": TITLE}
    description = "Bring a window to the front (switch to it)."

    def execute(self, **p: Any) -> ToolResult:
        def go():
            hwnd = find(p.get("title", ""))
            bring_to_front(hwnd)
            return f"Switched to {win32gui.GetWindowText(hwnd)}"
        return run(self.name, go)


@ToolRegistry.register("arrange_window")
class ArrangeWindowTool(_WindowTool):
    name = "arrange_window"
    params: ClassVar[dict] = {"title": TITLE, "layout": {"type": "string", "enum": list(LAYOUTS),
                                         "description": "Where to put it."}}
    description = ("Snap a window to the left or right half of the screen, or maximise, "
                   "minimise or restore it.")

    def execute(self, **p: Any) -> ToolResult:
        def go():
            layout = str(p.get("layout", "")).lower().replace("maximize", "maximise").replace(
                "minimize", "minimise")
            if layout not in LAYOUTS:
                raise ValueError(f"layout must be one of {', '.join(LAYOUTS)}")
            hwnd = find(p.get("title", ""))
            arrange(hwnd, layout)
            return f"{win32gui.GetWindowText(hwnd)}: {layout}"
        return run(self.name, go)


@ToolRegistry.register("close_window")
class CloseWindowTool(_WindowTool):
    name = "close_window"
    params: ClassVar[dict] = {"title": TITLE, "tab": {
        "type": "boolean", "description": "true: close only the current tab (browser, editor) with Ctrl+W."}}
    description = ("Close a window the normal way (the app can still ask to save), or with tab=true "
                   "only its current tab. Browser titles end in 'Brave' or 'Google Chrome'. The user is "
                   "always asked first.")

    def execute(self, **p: Any) -> ToolResult:
        def go():
            hwnd = find(p.get("title", ""))
            title = win32gui.GetWindowText(hwnd)
            if p.get("tab"):
                bring_to_front(hwnd)
                for key, up in ((win32con.VK_CONTROL, 0), (ord("W"), 0), (ord("W"), 2), (win32con.VK_CONTROL, 2)):
                    win32api.keybd_event(key, 0, up, 0)  # 2 = KEYEVENTF_KEYUP
                return f"Closed the current tab of {title}"
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            return f"Asked {title} to close"
        return run(self.name, go)
