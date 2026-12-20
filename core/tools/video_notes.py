"""video_notes (MK III, from the $0 expansion pack F-07): notes from a YouTube video or podcast
link. The audio is downloaded with yt-dlp into ~/AlfredWorkspace/Lectures and run through the
lecture recorder's pipeline in a low-priority background process: timestamped transcript,
chapters, summary with formulas, 5 revision cards. Announced as a finished background task."""
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

ROOT = Path(__file__).resolve().parents[2]


@ToolRegistry.register("video_notes")
class VideoNotesTool(BaseTool):
    is_local = False

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="video_notes",
            description=("Make study notes from a video or podcast link (YouTube and most video/audio sites): "
                         "transcript with timestamps, chapters, summary, formulas and 5 revision cards, saved in "
                         "AlfredWorkspace/Lectures. Runs in the background; the user is told when it's done. "
                         "Long videos take several minutes."),
            parameters={"type": "object", "required": ["url"],
                        "properties": {"url": {"type": "string", "description": "The full http(s) link"}}},
            category="study", timeout_seconds=20)

    def execute(self, **p: Any) -> ToolResult:
        from shared import tasks
        from voice_daemon.lecture import start_url
        url = str(p.get("url") or "").strip()
        u = urlparse(url)
        if u.scheme not in ("http", "https") or not u.netloc:
            return ToolResult(tool_name="video_notes", success=False, content="That needs a full web link (https://...).")
        model = tomllib.loads((ROOT / "core/config/openjarvis.toml").read_text(encoding="utf-8"))["intelligence"]["default_model"]
        tid = tasks.add(f"notes from {u.netloc}{u.path[:40]}")
        start_url(url, model, tid)
        return ToolResult(tool_name="video_notes", content="Working on the notes in the background. I'll say when they're ready.")
