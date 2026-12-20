"""clipboard_read / clipboard_write (MK III, from the $0 expansion pack F-17): "fix the grammar in
what I copied", "summarise it", "make a card from it", "what does this screenshot say".
clipboard_read returns the copied text, or the text in a copied image read by the local model
(Gemma 4 sees images; nothing leaves the PC). Something that looks like a copied password or key
is not read. clipboard_write puts Alfred's result back, ready to paste."""
import base64
import io
import re
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

MAX_CHARS = 20000
OCR = ("Transcribe all the text in this image exactly, keeping line breaks and the reading order. "
       "Reply with the text only. If there is no text, reply: (no text)")


def looks_secret(text: str) -> bool:
    """A single token of 12+ characters mixing letters with digits or symbols: a password, key or token."""
    t = text.strip()
    return (" " not in t and "\n" not in t and len(t) >= 12
            and bool(re.search(r"[A-Za-z]", t)) and bool(re.search(r"[\d\W_]", t))
            and not re.match(r"https?://", t))


def get_clipboard() -> tuple[str, Any]:
    """("text", str) or ("image", PIL image) or ("empty", None)."""
    from PIL import ImageGrab
    grab = ImageGrab.grabclipboard()
    if grab is not None and not isinstance(grab, list):
        return "image", grab
    import win32clipboard
    win32clipboard.OpenClipboard()
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
            return "text", win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()
    return "empty", None


def read_image(img) -> str:
    import httpx
    import os
    from core.tools.screen import MODEL
    ctx = int(os.environ.get("JARVIS_NUM_CTX", "16384"))  # same as the brain: no model reload
    img = img.convert("RGB")
    if img.width > 1600:
        img = img.resize((1600, int(img.height * 1600 / img.width)))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    r = httpx.post("http://127.0.0.1:11434/api/chat", timeout=120, json={
        "model": MODEL, "stream": False, "options": {"num_ctx": ctx},
        "messages": [{"role": "user", "content": OCR, "images": [base64.b64encode(buf.getvalue()).decode()]}]})
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


@ToolRegistry.register("clipboard_read")
class ClipboardReadTool(BaseTool):
    is_local = False  # copied text is untrusted: OpenJarvis's injection scan runs on it

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="clipboard_read",
            description=("Read what the user copied: text, or the text inside a copied screenshot/image. Use for "
                         "'fix the grammar in what I copied', 'summarise this', 'translate what I copied', "
                         "'make a card from it'. Then clipboard_write the result if they want it back."),
            parameters={"type": "object", "properties": {}}, category="desktop", timeout_seconds=150)

    def execute(self, **p: Any) -> ToolResult:
        try:
            kind, value = get_clipboard()
            if kind == "image":
                text = read_image(value)
                return ToolResult(tool_name="clipboard_read", content=f"[text read from the copied image]\n{text[:MAX_CHARS]}")
        except Exception as exc:  # noqa: BLE001 - clipboard busy, model down
            return ToolResult(tool_name="clipboard_read", success=False, content=f"Couldn't read the clipboard ({type(exc).__name__}).")
        if kind == "empty" or not str(value).strip():
            return ToolResult(tool_name="clipboard_read", success=False, content="The clipboard is empty.")
        if looks_secret(value):
            return ToolResult(tool_name="clipboard_read", success=False,
                              content="The clipboard holds what looks like a password or key, so I won't read it.")
        cut = "" if len(value) <= MAX_CHARS else f"\n[cut at {MAX_CHARS} characters]"
        return ToolResult(tool_name="clipboard_read", content=value[:MAX_CHARS] + cut)


@ToolRegistry.register("clipboard_write")
class ClipboardWriteTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="clipboard_write",
            description="Put text on the clipboard so the user can paste it (e.g. the corrected or summarised version).",
            parameters={"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}},
            category="desktop", timeout_seconds=10)

    def execute(self, **p: Any) -> ToolResult:
        import win32clipboard
        text = str(p.get("text") or "")
        if not text.strip():
            return ToolResult(tool_name="clipboard_write", success=False, content="Nothing to copy.")
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
        return ToolResult(tool_name="clipboard_write", content=f"Copied {len(text)} characters; ready to paste.")
