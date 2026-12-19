"""Folder tools (PRD FR-2): list, make, move and delete, only inside the trust level's allowed
folders (the gateway checks every path). Deleting goes to the Recycle Bin, never a permanent
delete, and the gateway always asks first."""
import os
import shutil
from pathlib import Path
from typing import Any, ClassVar

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

PATH = {"type": "string", "description": "Path starting with ~ (the user's home), e.g. ~/AlfredWorkspace/site"}
MAX_LISTED = 200


def describe(path: Path) -> str:
    """'folder X (N files)' or 'file X': what a delete would remove, for the approval prompt."""
    if path.is_dir():
        n = sum(len(files) for _, _, files in os.walk(path))
        return f"folder {path} ({n} file{'s' * (n != 1)})"
    return f"file {path}"


def recycle(path: Path) -> None:
    """Send to the Recycle Bin (undoable from there), with no Windows dialogs."""
    from win32com.shell import shell, shellcon
    flags = (shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT
             | shellcon.FOF_NOERRORUI)
    code, aborted = shell.SHFileOperation((0, shellcon.FO_DELETE, str(path), None, flags, None, None))
    if code or aborted or path.exists():
        raise OSError(f"Windows could not move it to the Recycle Bin (code {code})")


def result(tool: str, fn) -> ToolResult:
    try:
        return ToolResult(tool_name=tool, content=fn())
    except (OSError, ValueError) as exc:
        return ToolResult(tool_name=tool, success=False, content=str(exc))


class _FileTool(BaseTool):
    is_local = True
    name = description = ""
    params: ClassVar[dict] = {}

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name=self.name, description=self.description,
                        parameters={"type": "object", "required": list(self.params),
                                    "properties": self.params},
                        category="file", timeout_seconds=60)


@ToolRegistry.register("list_folder")
class ListFolderTool(_FileTool):
    name, params = "list_folder", {"path": PATH}
    description = "List what is in a folder: sub-folders first, then files with sizes."

    def execute(self, **p: Any) -> ToolResult:
        def run():
            path = Path(p["path"])
            if not path.is_dir():
                raise ValueError(f"{path} is not a folder")
            items = sorted(path.iterdir(), key=lambda i: (not i.is_dir(), i.name.lower()))
            lines = [f"{i.name}/" if i.is_dir() else f"{i.name}  ({i.stat().st_size / 1e3:.0f} KB)"
                     for i in items[:MAX_LISTED]]
            more = len(items) - MAX_LISTED
            return "\n".join(lines + ([f"... and {more} more"] if more > 0 else [])) or "(empty)"
        return result(self.name, run)


@ToolRegistry.register("make_folder")
class MakeFolderTool(_FileTool):
    name, params = "make_folder", {"path": PATH}
    description = "Create a folder (and any missing parent folders)."

    def execute(self, **p: Any) -> ToolResult:
        def run():
            path = Path(p["path"])
            if path.exists():
                return f"{path} already exists"
            path.mkdir(parents=True)
            return f"Created {path}"
        return result(self.name, run)


@ToolRegistry.register("move_item")
class MoveItemTool(_FileTool):
    name = "move_item"
    params: ClassVar[dict] = {"source": PATH, "destination": {**PATH, "description": "New absolute path (rename) "
                                              "or an existing folder to move it into."}}
    description = "Move or rename a file or folder. Never overwrites anything."

    def execute(self, **p: Any) -> ToolResult:
        def run():
            src, dst = Path(p["source"]), Path(p["destination"])
            if not src.exists():
                raise ValueError(f"{src} does not exist")
            if dst.is_dir():
                dst = dst / src.name
            if dst.exists():
                raise ValueError(f"{dst} already exists; choose another name")
            shutil.move(str(src), str(dst))
            return f"Moved {src} to {dst}"
        return result(self.name, run)


@ToolRegistry.register("delete_item")
class DeleteItemTool(_FileTool):
    name, params = "delete_item", {"path": PATH}
    description = ("Delete a file or folder by moving it to the Recycle Bin (it can be restored "
                   "from there). The user is always asked first.")

    def execute(self, **p: Any) -> ToolResult:
        def run():
            path = Path(p["path"])
            if not path.exists():
                raise ValueError(f"{path} does not exist")
            what = describe(path)
            recycle(path)
            return f"Moved {what} to the Recycle Bin"
        return result(self.name, run)
