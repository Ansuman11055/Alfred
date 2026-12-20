"""download_document: save one document from the web (a code book, a datasheet, a paper) into
~/AlfredWorkspace/Downloads. The gateway always asks the user first. Only document types are
accepted (never programs or archives), the size is capped, every redirect hop is SSRF-checked,
and an existing file is never overwritten."""
import re
import urllib.parse
from pathlib import Path
from typing import Any

import httpx
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.security.ssrf import check_ssrf
from openjarvis.tools._stubs import BaseTool, ToolSpec

DOWNLOADS = Path.home() / "AlfredWorkspace" / "Downloads"
MAX_BYTES = 100 * 1024 * 1024
# extension: (content types that may carry it, leading bytes the file must start with or None)
ALLOWED = {
    ".pdf": (("application/pdf", "application/octet-stream"), b"%PDF"),
    ".docx": (("application/vnd.openxmlformats-officedocument", "application/octet-stream"), b"PK"),
    ".xlsx": (("application/vnd.openxmlformats-officedocument", "application/octet-stream"), b"PK"),
    ".pptx": (("application/vnd.openxmlformats-officedocument", "application/octet-stream"), b"PK"),
    ".doc": (("application/msword", "application/octet-stream"), b"\xd0\xcf\x11\xe0"),
    ".xls": (("application/vnd.ms-excel", "application/octet-stream"), b"\xd0\xcf\x11\xe0"),
    ".txt": (("text/plain",), None),
    ".csv": (("text/csv", "text/plain", "application/octet-stream"), None),
    ".dxf": (("application/dxf", "image/vnd.dxf", "text/plain", "application/octet-stream"), None),
    ".dwg": (("application/acad", "image/vnd.dwg", "application/octet-stream"), b"AC10"),
}
TYPE_TO_EXT = {"application/pdf": ".pdf", "text/plain": ".txt", "text/csv": ".csv"}
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AlfredDownloader/1.0"}


class Refused(ValueError):
    pass


def choose_name(url: str, content_type: str, name: str | None) -> str:
    """A safe file name with an allowed extension, from the given name or the URL."""
    url_name = Path(urllib.parse.unquote(urllib.parse.urlparse(url).path)).name
    ext = Path(url_name).suffix.lower()
    if ext not in ALLOWED:
        ext = TYPE_TO_EXT.get(content_type, "")
    if ext not in ALLOWED:
        raise Refused(f"'{content_type or 'unknown'}' is not a document type I download "
                      f"(allowed: {', '.join(sorted(ALLOWED))})")
    if not any(content_type.startswith(t) for t in ALLOWED[ext][0]) and content_type:
        raise Refused(f"the server says this is '{content_type}', not a {ext} document")
    stem = re.sub(r"[^A-Za-z0-9 _.()-]+", "_", Path(name or url_name or "document").stem).strip(" ._")
    return f"{stem[:80] or 'document'}{ext}"


def free_file(folder: Path, file_name: str) -> Path:
    path, stem, ext, n = folder / file_name, Path(file_name).stem, Path(file_name).suffix, 1
    while path.exists():
        n += 1
        path = folder / f"{stem} ({n}){ext}"
    return path


def fetch(url: str, name: str | None, folder: Path = DOWNLOADS) -> Path:
    """Download url into folder, following up to 5 redirects with an SSRF check on each hop."""
    for _ in range(6):
        if err := check_ssrf(url):
            raise Refused(f"blocked address: {err}")
        with httpx.stream("GET", url, headers=HEADERS, timeout=30, follow_redirects=False) as r:
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                url = urllib.parse.urljoin(str(r.url), r.headers["location"])
                continue
            if r.status_code >= 400:
                raise Refused(f"the server answered HTTP {r.status_code}")
            if int(r.headers.get("content-length") or 0) > MAX_BYTES:
                raise Refused("the file is larger than 100 MB")
            content_type = r.headers.get("content-type", "").split(";")[0].strip().lower()
            file_name = choose_name(url, content_type, name)
            magic = ALLOWED[Path(file_name).suffix][1]
            folder.mkdir(parents=True, exist_ok=True)
            path, size = free_file(folder, file_name), 0
            part = path.with_suffix(path.suffix + ".part")
            try:
                with part.open("wb") as f:
                    for chunk in r.iter_bytes(65536):
                        if size == 0 and magic and not chunk.startswith(magic):
                            raise Refused(f"the file is not really a {path.suffix} document")
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise Refused("the file is larger than 100 MB")
                        f.write(chunk)
                part.rename(path)
            finally:
                part.unlink(missing_ok=True)
            return path
    raise Refused("too many redirects")


@ToolRegistry.register("download_document")
class DownloadDocumentTool(BaseTool):
    is_local = False

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="download_document",
            description=("Download one document (PDF, Word, Excel, text, CSV, DXF, DWG) from a "
                         "web address into AlfredWorkspace/Downloads. The user is asked to approve "
                         "first. Find the address with research first; prefer the publisher's or "
                         "a government site, and never pirated copies."),
            parameters={"type": "object", "required": ["url"], "properties": {
                "url": {"type": "string", "description": "Direct http(s) link to the document."},
                "name": {"type": "string", "description": "Optional file name, e.g. 'Python tutorial'."}}},
            category="network",
            timeout_seconds=300,
        )

    def execute(self, **p: Any) -> ToolResult:
        try:
            path = fetch(str(p.get("url") or ""), p.get("name"))
        except (Refused, httpx.HTTPError) as exc:
            return ToolResult(tool_name="download_document", success=False,
                              content=f"Not downloaded: {exc}")
        return ToolResult(tool_name="download_document",
                          content=f"Saved {path.name} ({path.stat().st_size / 1e6:.1f} MB) in {path.parent}")
