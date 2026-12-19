"""deep_research: You.com's Research API (multi-step search and reasoning with cited sources),
paid from the user's You.com credits. Costs per call (lite $0.012, standard $0.05, deep $0.10 on
2026-12-19), so the gateway asks every time."""
import os
from typing import Any

import httpx
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

URL = "https://api.you.com/v1/research"
EFFORT = {"lite": 30, "standard": 60, "deep": 150}  # tier -> client timeout (docs: <10 s, 10-30 s, <120 s)
COST = {"lite": "about 1 cent", "standard": "about 5 cents", "deep": "about 10 cents"}


def research(question: str, effort: str = "standard") -> str:
    key = os.environ.get("YOUDOTCOM_API_KEY")
    if not key:
        raise PermissionError("Deep research needs the You.com key (YOUDOTCOM_API_KEY).")
    r = httpx.post(URL, timeout=EFFORT[effort], headers={"X-API-Key": key},
                   json={"input": question[:40_000], "research_effort": effort})
    r.raise_for_status()
    out = r.json().get("output") or {}
    sources = "\n".join(f"[{i}] {s.get('title', '')} - {s.get('url', '')}"
                        for i, s in enumerate(out.get("sources") or [], 1))
    return f"{out.get('content') or 'No answer.'}\n\nSources:\n{sources or '(none)'}"


@ToolRegistry.register("deep_research")
class DeepResearchTool(BaseTool):
    is_local = False  # web text: injection-scanned

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="deep_research",
            description=("Thorough, multi-source research with citations (You.com Research), for "
                         "questions that need many sources or a comparison, e.g. 'compare IS 456 and "
                         "Eurocode 2 on minimum shear steel'. Costs the user's You.com credit, so use "
                         "research for quick questions. effort: lite, standard (default) or deep."),
            parameters={"type": "object", "required": ["question"], "properties": {
                "question": {"type": "string"},
                "effort": {"type": "string", "enum": list(EFFORT)}}},
            category="network", timeout_seconds=180)

    def execute(self, **p: Any) -> ToolResult:
        effort = str(p.get("effort") or "standard").lower()
        if effort not in EFFORT:
            effort = "standard"
        try:
            return ToolResult(tool_name="deep_research", content=research(str(p.get("question") or ""), effort))
        except PermissionError as exc:
            return ToolResult(tool_name="deep_research", success=False, content=str(exc))
        except (httpx.HTTPError, ValueError) as exc:
            return ToolResult(tool_name="deep_research", success=False,
                              content=f"You.com Research didn't answer ({type(exc).__name__}).")
