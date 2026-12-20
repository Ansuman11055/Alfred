"""Play a specific YouTube video: search YouTube's own results page (free, no key, no sign-in)
and open the top video in the user's browser. The gateway asks first, like opening the browser."""
import json
import re
from typing import Any
from urllib.parse import quote_plus

import httpx
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

# shortcut: scrapes the results page's embedded JSON, which YouTube may change; upgrade to the
# YouTube Data API (free key) if the pattern stops matching.
VIDEO = re.compile(r'"videoRenderer":\{"videoId":"([\w-]{11})".*?"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"', re.S)


def top_video(query: str, page: str | None = None) -> tuple[str, str] | None:
    """(video id, title) of the first video result for query, or None."""
    if page is None:
        r = httpx.get("https://www.youtube.com/results?search_query=" + quote_plus(query), timeout=15,
                      headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"})
        r.raise_for_status()
        page = r.text
    m = VIDEO.search(page)
    return (m.group(1), json.loads(f'"{m.group(2)}"')) if m else None


@ToolRegistry.register("play_youtube")
class PlayYouTubeTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="play_youtube",
            description=("Play a specific video on YouTube: searches YouTube and opens the top result in "
                         "the user's browser. Use for 'play X on YouTube', 'put on the video about Y', "
                         "'play the latest video by Z'. Put the creator and topic in query."),
            parameters={"type": "object",
                        "properties": {"query": {"type": "string",
                                                 "description": "What to search, e.g. 'Hari Sisters latest video'."}},
                        "required": ["query"]},
            category="desktop",
        )

    def execute(self, **params: Any) -> ToolResult:
        from core.tools.open_app import open_url
        query = str(params.get("query", "")).strip()
        try:
            hit = top_video(query)
        except httpx.HTTPError as exc:
            return ToolResult(tool_name="play_youtube", success=False, content=f"YouTube search failed ({exc}).")
        if hit is None:
            return ToolResult(tool_name="play_youtube", success=False, content=f"No YouTube video found for '{query}'.")
        vid, title = hit
        open_url(f"https://www.youtube.com/watch?v={vid}")
        return ToolResult(tool_name="play_youtube", content=f"Playing '{title}' on YouTube.")
