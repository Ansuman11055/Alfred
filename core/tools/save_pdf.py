"""save_pdf: turn an answer (from Alfred or the cloud helper) into an A4 PDF in
~/AlfredWorkspace/Documents. Always a new file, never an overwrite, so it doesn't ask. Printed by
Edge's engine (headless, its own temporary profile)."""
import html
import re
import subprocess
import tempfile
import winreg
from pathlib import Path
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from core.tools.download_document import free_file


def print_pdf(html_path: Path, pdf_path: Path) -> None:
    edge = winreg.QueryValue(winreg.HKEY_LOCAL_MACHINE,
                             r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe")
    with tempfile.TemporaryDirectory() as profile:  # its own profile: never touches the user's Edge
        subprocess.run([edge, "--headless", "--edge-skip-compat-layer-relaunch", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={profile}", f"--print-to-pdf={pdf_path}",
                        html_path.as_uri()], check=True, timeout=90, capture_output=True)
    if not pdf_path.exists():
        raise RuntimeError("Edge did not write the PDF")

FOLDER = Path.home() / "AlfredWorkspace" / "Documents"
CSS = ("@page{size:A4;margin:18mm} body{font:11pt/1.5 'Segoe UI',sans-serif;color:#111} "
       "h1{font-size:18pt;margin:0 0 4mm} h2{font-size:13pt;margin:6mm 0 2mm} "
       "pre{background:#f4f4f4;padding:3mm;white-space:pre-wrap} li{margin:1mm 0}")


def bold(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text))


def to_html(title: str, text: str) -> str:
    """Plain text or simple Markdown (#/## headings, - or 1. lists, **bold**, ``` blocks) as HTML."""
    out, in_list, in_code = [f"<h1>{html.escape(title)}</h1>"], False, False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            out.append("</pre>" if in_code else "<pre>")
            in_code = not in_code
            continue
        if in_code:
            out.append(html.escape(line) + "\n")
            continue
        item = re.match(r"\s*(?:[-*]|\d+[.)])\s+(.*)", line)
        if in_list and not item:
            out.append("</ul>")
            in_list = False
        esc = bold(line.strip())
        if item:
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{bold(item.group(1))}</li>")
        elif line.startswith("#"):
            out.append(f"<h2>{esc.lstrip('#').strip()}</h2>")
        elif esc:
            out.append(f"<p>{esc}</p>")
    out.append("</ul>" if in_list else "")
    out.append("</pre>" if in_code else "")
    return f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title><style>{CSS}</style>{''.join(out)}"


@ToolRegistry.register("save_pdf")
class SavePdfTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="save_pdf",
            description=("Save text as an A4 PDF in AlfredWorkspace/Documents, e.g. an answer from "
                         "ask_cloud or research when the user says 'make it a PDF'. Pass the full "
                         "text; simple Markdown (headings, lists, bold) is kept."),
            parameters={"type": "object", "required": ["title", "text"], "properties": {
                "title": {"type": "string"}, "text": {"type": "string"}}},
            category="files", timeout_seconds=120)

    def execute(self, **p: Any) -> ToolResult:
        title, text = str(p.get("title") or "Alfred notes").strip()[:120], str(p.get("text") or "")
        if not text.strip():
            return ToolResult(tool_name="save_pdf", success=False, content="There's no text to save.")
        FOLDER.mkdir(parents=True, exist_ok=True)
        stem = re.sub(r"[^A-Za-z0-9 _.()-]+", "_", title).strip(" ._")[:80] or "Alfred notes"
        pdf = free_file(FOLDER, f"{stem}.pdf")
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "page.html"
            page.write_text(to_html(title, text), encoding="utf-8")
            try:
                print_pdf(page, pdf)
            except Exception as exc:  # noqa: BLE001 - Edge missing or failed: say so
                return ToolResult(tool_name="save_pdf", success=False, content=f"Couldn't make the PDF ({exc}).")
        return ToolResult(tool_name="save_pdf", content=f"Saved {pdf}")
