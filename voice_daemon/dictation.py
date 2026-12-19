"""Dictation: "type this ..." puts the user's own words into whatever window has focus, exactly as
heard (no LLM in between). Typed as Unicode keystrokes, so the clipboard is left alone. Never into
a terminal, where typed text could run as a command."""
import ctypes
import re
from ctypes import wintypes

import win32gui
import win32process
from psutil import Process

DICTATE = re.compile(r"^\W*(?:alfred\W*)?(?:type|dictate|write down)\b[\s,:]*(?:this|that)?[\s,:]*(.+)$",
                     re.IGNORECASE | re.DOTALL)
TERMINALS = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "wt.exe", "conhost.exe",
             "openconsole.exe", "bash.exe", "wsl.exe", "mintty.exe"}

INPUT_KEYBOARD, KEYEVENTF_UNICODE, KEYEVENTF_KEYUP = 1, 0x0004, 0x0002


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def spoken_text(utterance: str) -> str | None:
    """'Type this: see you at five' -> 'see you at five'; None if it isn't a dictation."""
    m = DICTATE.match(utterance.strip())
    return m.group(1).strip() if m and m.group(1).strip() else None


def focused_app() -> str:
    _, pid = win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow())
    try:
        return Process(pid).name().lower()
    except Exception:  # noqa: BLE001 - window gone between the two calls
        return ""


def type_text(text: str) -> str:
    """Type into the focused window; returns the app name, or raises PermissionError for terminals."""
    app = focused_app()
    if app in TERMINALS or not app:
        raise PermissionError(app or "no window")
    events = []
    for ch in text:
        for code in ([ord(ch)] if ord(ch) < 0x10000 else
                     [0xD800 + ((ord(ch) - 0x10000) >> 10), 0xDC00 + ((ord(ch) - 0x10000) & 0x3FF)]):
            for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
                events.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(0, code, flags, 0, 0)))
    arr = (INPUT * len(events))(*events)
    ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))
    return app
