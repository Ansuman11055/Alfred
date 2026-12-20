"""Dictation: "type this ..." puts the user's own words into whatever window has focus, cleaned up
(fillers, doubled words, punctuation; see cleanup) unless they say "type exactly ...". Typed as Unicode keystrokes, so the clipboard is left alone. Never into
a terminal, where typed text could run as a command."""
import ctypes
import re
import tomllib
from pathlib import Path
from ctypes import wintypes

import win32gui
import win32process
from psutil import Process

FILLERS = re.compile(r"\b(?:um+|uh+|erm+|er|ah+|hmm+|mm+)\b[,.]?\s*", re.IGNORECASE)
DOUBLED = re.compile(r"\b(\w+)(\s+\1\b)+", re.IGNORECASE)
POLISH_MIN_WORDS, POLISH_TIMEOUT_S = 6, 4.0
OLLAMA = "http://127.0.0.1:11434/api/chat"
POLISH = ("Fix punctuation, capital letters and obvious speech-to-text slips in this dictated text. Remove "
          "filler words. Do not add, remove or reword anything else; keep the speaker's words and order. "
          "Reply with the text only.")
EXACT = re.compile(r"^\W*(?:alfred\W*)?type\s+(?:exactly|verbatim)\b", re.IGNORECASE)
DICTATE = re.compile(r"^\W*(?:alfred\W*)?(?:type|dictate|write down)\b(?:\s+(?:exactly|verbatim)\b)?[\s,:]*(?:this|that)?[\s,:]*(.+)$",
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


def basic_clean(text: str) -> str:
    """No model needed: fillers and doubled words out, capital first letter, end punctuation."""
    t = DOUBLED.sub(r"\1", FILLERS.sub("", text)).strip(" ,")
    t = re.sub(r"\s{2,}", " ", t)
    if not t:
        return text
    t = t[0].upper() + t[1:]
    return t if t[-1] in ".?!:;" else t + "."


def same_words(a: str, b: str) -> bool:
    """The polished text must keep the speaker's words: at least 85 % of them, and not grow by
    more than 15 % (punctuation and case don't count)."""
    wa, wb = re.findall(r"[a-z0-9']+", a.lower()), re.findall(r"[a-z0-9']+", b.lower())
    if not wa:
        return False
    kept = sum(1 for w in wa if w in set(wb)) / len(wa)
    return kept >= 0.85 and len(wb) <= len(wa) * 1.15 + 1


def cleanup(text: str, exact: bool = False) -> str:
    """What to type for dictated words: exact if asked; else the model's polish when it keeps the
    speaker's words, otherwise the basic clean-up (also when the model is slow or not loaded)."""
    if exact:
        return text
    basic = basic_clean(text)
    if len(basic.split()) < POLISH_MIN_WORDS:
        return basic
    try:
        import httpx
        model = tomllib.loads((Path(__file__).resolve().parents[1] / "core/config/openjarvis.toml")
                              .read_text(encoding="utf-8"))["intelligence"]["default_model"]
        r = httpx.post(OLLAMA, timeout=POLISH_TIMEOUT_S, json={
            "model": model, "stream": False, "think": False,
            "options": {"temperature": 0.1},
            "messages": [{"role": "system", "content": POLISH}, {"role": "user", "content": basic}]})
        r.raise_for_status()
        polished = r.json()["message"]["content"].strip().strip('"')
    except Exception:  # noqa: BLE001 - model busy, unloaded or slow: the basic clean-up will do
        return basic
    return polished if polished and same_words(basic, polished) else basic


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
