"""Spoken approvals: turn a pending gateway request into a question Alfred can say, and turn the
user's spoken answer into approve / deny / unclear. Approval needs a clear, whole-utterance yes;
anything that sounds like a no denies."""
import re
from urllib.parse import urlparse

PHRASES = {
    "delete_item": "move {t} to the Recycle Bin",
    "move_item": "move {t}",
    "make_folder": "create the folder {t}",
    "file_write": "write to {t}",
    "close_window": "close {t}",
    "arrange_window": "rearrange {t}",
    "open_app": "open {t}",
    "plan_study": "put {t}",
    "play_youtube": "play {t}",
    "download_document": "download a document from {t}",
}
# "proof" / "a proof" / "prove": how Whisper hears "approve" on the laptop mic (2026-12-20 log).
# Safe to accept: voice ID has already checked it is the user.
APPROVE = re.compile(r"^\W*(yes|yes please|yeah|ap+rou?v\w*|(a\s*)?proo?f|prove[ds]?|go ahead|do it|allow it|please do|"
                     r"ok(ay)?|sure)\W*(sir|alfred)?\W*$", re.IGNORECASE)
DENY = re.compile(r"\b(no|nope|deny|denied|don'?t|do not|cancel|stop|wait)\b", re.IGNORECASE)


def question(tool: str, target: str) -> str:
    if target.startswith(("http://", "https://")):
        target = urlparse(target).netloc.removeprefix("www.")  # never read a whole URL aloud
    elif len(target) > 60:
        target = target.replace("\\", "/").rsplit("/", 1)[-1]  # a long path: just its last part
    action = PHRASES.get(tool, f"run {tool.replace('_', ' ')} on {{t}}").format(t=target)
    return f"Sir, may I {action}? Say approve or deny."


def decide(text: str) -> bool | None:
    """True = approve, False = deny, None = not understood (ask once more)."""
    if DENY.search(text):
        return False
    return True if APPROVE.match(text) else None
