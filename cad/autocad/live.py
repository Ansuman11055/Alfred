"""Live AutoCAD tools over COM (pywin32): they act on the drawing open on screen, so they only work
while AutoCAD is running, and the gateway asks before acad_insert_drawing changes anything."""
import json
import time
from collections import Counter
from typing import Any

import pythoncom
import pywintypes
import win32com.client
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from cad import PROJECTS
from cad.autocad.tools import NAME

RPC_E_CALL_REJECTED = -2147418111  # AutoCAD is busy and turned the call away before running it
MK_E_UNAVAILABLE = -2147221021  # no running instance
BUSY_WAIT_S = 15


class AcadUnavailable(RuntimeError):
    pass


def r(call):
    """Make one COM call, retrying while AutoCAD rejects it as busy. A rejected call never ran,
    so retrying is safe even for calls that change the drawing. pywin32 reports a rejected
    name lookup as AttributeError, so that is retried too."""
    deadline = time.monotonic() + BUSY_WAIT_S
    while True:
        try:
            return call()
        except (pywintypes.com_error, AttributeError) as exc:
            rejected = isinstance(exc, AttributeError) or exc.hresult == RPC_E_CALL_REJECTED
            if not rejected or time.monotonic() > deadline:
                raise
            time.sleep(0.1)


def acad_doc():
    """The active AutoCAD drawing, or AcadUnavailable with a reason the user can act on."""
    try:
        app = win32com.client.Dispatch(
            pythoncom.GetActiveObject("AutoCAD.Application").QueryInterface(pythoncom.IID_IDispatch))
    except pywintypes.com_error as exc:
        if exc.hresult == MK_E_UNAVAILABLE:
            raise AcadUnavailable("AutoCAD is not running; open it with a drawing first") from exc
        raise
    if r(lambda: app.Documents.Count) == 0:
        raise AcadUnavailable("AutoCAD has no drawing open")
    return r(lambda: app.ActiveDocument)


def with_acad(tool: str, action) -> ToolResult:
    """Run action(doc) in a COM apartment on this (worker) thread."""
    pythoncom.CoInitialize()
    try:
        return ToolResult(tool_name=tool, content=json.dumps(action(acad_doc())))
    except AcadUnavailable as exc:
        return ToolResult(tool_name=tool, success=False, content=str(exc))
    except (pywintypes.com_error, AttributeError):
        return ToolResult(tool_name=tool, success=False, content=(
            "AutoCAD stayed busy: finish or cancel the current command (press Esc) and try again"))
    finally:
        pythoncom.CoUninitialize()


def point(x: float, y: float):
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, (x, y, 0.0))


@ToolRegistry.register("acad_insert_drawing")
class InsertDrawingTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="acad_insert_drawing",
            description=("Put a drawing Alfred made (a .dxf in CAD_Projects, by its name) into "
                         "the drawing open in AutoCAD, to the right of what is already there."),
            parameters={"type": "object", "required": ["name"], "properties": {"name": NAME}},
            category="cad",
            timeout_seconds=60,
        )

    def execute(self, **p: Any) -> ToolResult:
        name = str(p.get("name") or "")
        path = (PROJECTS / name).with_suffix(".dxf")
        if path.parent != PROJECTS or not path.is_file():
            made = sorted(f.stem for f in PROJECTS.glob("*.dxf")) if PROJECTS.exists() else []
            return ToolResult(tool_name="acad_insert_drawing", success=False,
                              content=f"No drawing called '{name}' in CAD_Projects. Available: {made}")

        def insert(doc):
            msp = r(lambda: doc.ModelSpace)
            before = r(lambda: msp.Count)
            x = r(lambda: doc.GetVariable("EXTMAX"))[0] + 1000 if before else 0.0  # clear of existing work
            r(lambda: doc.Import(str(path), point(x, 0.0), 1.0))
            r(lambda: doc.Application.ZoomExtents())
            return {"inserted": path.name, "into": r(lambda: doc.Name), "at_x_mm": round(x),
                    "entities_added": r(lambda: msp.Count) - before}
        return with_acad("acad_insert_drawing", insert)


@ToolRegistry.register("acad_selection_info")
class SelectionInfoTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="acad_selection_info",
            description=("Describe what is selected in the open AutoCAD drawing (or the whole "
                         "drawing if nothing is selected): counts by object type and layer."),
            parameters={"type": "object", "properties": {}},
            category="cad",
            timeout_seconds=30,
        )

    def execute(self, **p: Any) -> ToolResult:
        def describe(doc):
            picked = r(lambda: doc.PickfirstSelectionSet)
            n_picked = r(lambda: picked.Count)
            source = picked if n_picked else r(lambda: doc.ModelSpace)
            items = [r(lambda i=i: source.Item(i)) for i in range(r(lambda: source.Count))]
            return {"drawing": r(lambda: doc.Name), "selected": n_picked, "objects": len(items),
                    "by_type": dict(Counter(r(lambda e=e: e.ObjectName).removeprefix("AcDb")
                                            for e in items)),
                    "by_layer": dict(Counter(r(lambda e=e: e.Layer) for e in items))}
        return with_acad("acad_selection_info", describe)
