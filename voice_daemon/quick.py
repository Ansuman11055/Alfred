"""Instant answers (experimental): a few everyday questions answered here, with no trip to the
language model, so the reply starts as soon as the words are transcribed. Anything longer or
more specific ("what time is it in London?") still goes to Alfred's brain."""
import ctypes
import re
from datetime import datetime

from voice_daemon.lines import say as phrase

TIME = re.compile(r"\bwhat(?:'s| is)?\s+(?:the\s+)?time\b|\bwhat time is it\b|\btell me the time\b", re.I)
DATE = re.compile(r"\bwhat(?:'s| is)?\s+(?:the\s+|today'?s\s+)?date\b|\bwhat day is (?:it|today)\b", re.I)
HOW = re.compile(r"^\W*(?:alfred\W*)?(?:how are you|how are you doing)(?:\W*alfred)?\W*$", re.I)
THERE = re.compile(r"^\W*(?:alfred\W*)?(?:are you there|you there)(?:\W*alfred)?\W*$", re.I)
ELSEWHERE = re.compile(r"\b(in|at|for)\s+(?!the\b)[a-z]", re.I)  # "time in London": the brain answers


def answer(text: str, now: datetime) -> str | None:
    """The reply to say at once, or None to ask the brain."""
    if len(text.split()) > 9 or ELSEWHERE.search(text):
        return None
    if TIME.search(text):
        h = now.hour % 12 or 12
        return f"It's {h}:{now.minute:02d} {'AM' if now.hour < 12 else 'PM'}, sir."
    if DATE.search(text):
        return f"It's {now:%A}, the {now.day} {now:%B} {now.year}, sir."
    if HOW.search(text):
        return phrase("how_are_you")
    if THERE.search(text):
        return phrase("are_you_there")
    return None


# Media keys: work with Brave/YouTube, Spotify and any player that listens to them.
MEDIA = [(re.compile(r"^\W*(alfred\W*)?(pause|resume|play)(\s+(the\s+)?(music|song|video|it))?\W*$", re.I), 0xB3),
         (re.compile(r"^\W*(alfred\W*)?(next|skip)(\s+(song|track|video))?\W*$", re.I), 0xB0),
         (re.compile(r"^\W*(alfred\W*)?(previous|last)\s+(song|track|video)\W*$", re.I), 0xB1)]


def media(text: str) -> bool:
    """Press a media key for "pause", "play", "next song", "previous track". True if it did."""
    for pattern, key in MEDIA:
        if pattern.search(text):
            ctypes.windll.user32.keybd_event(key, 0, 0, 0)
            ctypes.windll.user32.keybd_event(key, 0, 2, 0)  # 2 = key up
            return True
    return False


# YouTube's own keyboard shortcuts, pressed in the browser window showing YouTube (its title has
# "YouTube" only while YouTube is the open tab). k-style keys need the page focused, not a text box.
SHIFT = 0x10
SECS = re.compile(r"(\d+)\s*(?:s\b|sec|second)", re.I)
MINS = re.compile(r"(\d+)\s*(?:min|minute)", re.I)
NUMBERS = {"five": "5", "ten": "10", "fifteen": "15", "twenty": "20", "thirty": "30", "forty": "40",
           "fifty": "50", "sixty": "60", "a minute": "1 minute", "one minute": "1 minute", "two minutes": "2 minutes"}
AMOUNT = r"(\d+\s*(s|sec|second|min|minute)s?|a bit|a little)"
YT = [  # (pattern, what to press); a key is a VK code, or (SHIFT, vk) for a combination
    # back first: "skip back 10 seconds" is a rewind, not a skip ahead
    (re.compile(rf"\b(back|backwards?|rewind)\b.*\b{AMOUNT}\b|^\W*(alfred\W*)?(go back|rewind|skip back)( it)?\W*$", re.I), "back"),
    (re.compile(rf"\b(skip|forward|fast\s*forward|ahead)\b.*\b{AMOUNT}\b|\bskip (ahead|forward)\b", re.I), "fwd"),
    (re.compile(r"^\W*(alfred\W*)?(speed (it |the video )?up|play (it )?faster)\W*$", re.I), [(SHIFT, 0xBE)]),  # Shift+.
    (re.compile(r"^\W*(alfred\W*)?(slow (it |the video )?down|play (it )?slower)\W*$", re.I), [(SHIFT, 0xBC)]),  # Shift+,
    (re.compile(r"^\W*(alfred\W*)?(un)?mute( it| the video| youtube)?\W*$", re.I), [0x4D]),  # m
    (re.compile(r"^\W*(alfred\W*)?((go|make it|exit|leave) )?full ?screen\W*$|\bfull ?screen (the )?video\b", re.I), [0x46]),  # f
    (re.compile(r"^\W*(alfred\W*)?((turn )?(on|off) |show |hide )?(the )?(captions|subtitles)( on| off)?\W*$", re.I), [0x43]),  # c
    (re.compile(r"\b(restart|replay) (the |this )?video\b|^\W*(alfred\W*)?(start (it )?over|play (it )?from the (start|beginning))\W*$", re.I), [0x30]),  # 0
    (re.compile(r"\b(jump|go|skip) to (the )?(middle|halfway)\b", re.I), [0x35]),  # 5 = 50 %
]
MAX_YT_WORDS = 10


def seek_keys(text: str, key: int) -> list:
    """l / j skip 10 s each: "skip 30 seconds" is three presses; no number means 10 s."""
    secs = int(m.group(1)) if (m := SECS.search(text)) else 0
    secs += 60 * int(m.group(1)) if (m := MINS.search(text)) else 0
    return [key] * max(1, min(round((secs or 10) / 10), 60))


def youtube_keys(text: str) -> list | None:
    """The keys for a YouTube playback command, or None if it isn't one."""
    if len(text.split()) > MAX_YT_WORDS:
        return None
    for word, digits in NUMBERS.items():  # Whisper writes "ten seconds" as often as "10 seconds"
        text = re.sub(rf"\b{word}\b", digits, text, flags=re.I)
    for pattern, keys in YT:
        if pattern.search(text):
            return seek_keys(text, 0x4C if keys == "fwd" else 0x4A) if isinstance(keys, str) else keys
    return None


def youtube(text: str) -> str | None:
    """Do a YouTube command. None: not one (or no YouTube open). "": done."""
    keys = youtube_keys(text)
    if keys is None:
        return None
    from core.tools import windows
    try:
        hwnd = windows.find("youtube")
    except LookupError:
        return None  # no YouTube open: "speed up" etc. may mean something else; the brain decides
    windows.bring_to_front(hwnd)
    u = ctypes.windll.user32
    for key in keys:
        mods, vk = key if isinstance(key, tuple) else (None, key)
        if mods:
            u.keybd_event(mods, 0, 0, 0)
        u.keybd_event(vk, 0, 0, 0)
        u.keybd_event(vk, 0, 2, 0)
        if mods:
            u.keybd_event(mods, 0, 2, 0)
    return ""
