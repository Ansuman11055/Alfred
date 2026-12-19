from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec


@ToolRegistry.register("morning_brief")
class MorningBriefTool(BaseTool):
    is_local = False  # fetches weather/news; its output gets OpenJarvis's injection scan

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="morning_brief",
            description=("Get the user's morning brief: today's weather, calendar and top "
                         "headlines, already written in Alfred's voice. Use when asked for the "
                         "morning brief, the day's summary, or today's news and weather."),
            parameters={"type": "object", "properties": {}},
            category="digest",
            timeout_seconds=180,
        )

    def execute(self, **params: Any) -> ToolResult:
        from core.digest.morning_brief import run
        brief, _ = run()
        return ToolResult(tool_name="morning_brief", content=brief)
