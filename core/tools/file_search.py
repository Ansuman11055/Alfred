"""Search inside the user's files (PRD FR-18): find_files and file_excerpt over shared/file_index."""
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from shared import file_index

KINDS = ["any", "pdf", "word", "text", "drawing", "staad", "other"]


@ToolRegistry.register("find_files")
class FindFilesTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="find_files",
            description=("Find the user's files by name or by what is written inside them (PDFs, "
                         "Word, text, DXF drawings, STAAD models) in Documents, Desktop, Downloads, "
                         "CAD_Projects and AlfredWorkspace. Returns paths, dates and a matching "
                         "snippet. Then use file_excerpt to read what a file says."),
            parameters={"type": "object", "required": ["query"], "properties": {
                "query": {"type": "string", "description": "Words to look for, e.g. 'soil report SBC'."},
                "kind": {"type": "string", "enum": KINDS},
                "newer_than_days": {"type": "number"}}},
            category="files", timeout_seconds=20)

    def execute(self, **p: Any) -> ToolResult:
        hits = file_index.search(str(p.get("query") or ""), p.get("kind"), p.get("newer_than_days"))
        if not hits:
            empty = not file_index.connect().execute("SELECT 1 FROM files LIMIT 1").fetchone()
            return ToolResult(tool_name="find_files", content=(
                "The file index is still being built; try again in a few minutes." if empty
                else "No matching files."))
        return ToolResult(tool_name="find_files", content="\n".join(
            f"{h['path']} ({h['kind']}, modified {h['modified']}): {h['snippet']}" for h in hits))


@ToolRegistry.register("file_excerpt")
class FileExcerptTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="file_excerpt",
            description=("The passages of one file (a path from find_files) about the question, "
                         "so you can answer what the file says."),
            parameters={"type": "object", "required": ["path", "query"], "properties": {
                "path": {"type": "string"}, "query": {"type": "string"}}},
            category="files", timeout_seconds=20)

    def execute(self, **p: Any) -> ToolResult:
        path = file_index.indexed(str(p.get("path") or ""))
        text = file_index.excerpt(path, str(p.get("query") or "")) if path else ""
        return ToolResult(tool_name="file_excerpt", success=bool(text), content=text or (
            "That file has no readable text (a scan, a drawing without text, or an online-only "
            "OneDrive file)." if path else "That file isn't in the file index."))
