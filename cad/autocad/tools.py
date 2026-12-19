"""Alfred's AutoCAD tools. Headless ones write a new .dxf (never overwriting) plus an .svg preview
into ~/CAD_Projects and return verification data (DXF audit, entity count, layers, extents)."""
import json
from dataclasses import asdict
import re
from pathlib import Path
from typing import Any

from ezdxf import bbox
from ezdxf.addons.drawing import Frontend, RenderContext, config, layout, svg
from ezdxf.document import Drawing
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from cad import PROJECTS
from cad.autocad.drawings import Beam, DrawingInputError, Footing, draw_beam, draw_footing
from shared.schemas.cad import CadArtifactResult


def free_path(name: str, suffixes: tuple[str, ...] = (".dxf", ".svg")) -> Path:
    """~/CAD_Projects/<name><suffixes[0]> with a safe name; adds -2, -3 ... until no file with
    that name and any of the suffixes exists, so nothing is ever overwritten."""
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")[:60] or "drawing"
    PROJECTS.mkdir(exist_ok=True)
    path, n = PROJECTS / f"{stem}{suffixes[0]}", 1
    while any(path.with_suffix(s).exists() for s in suffixes):
        n += 1
        path = PROJECTS / f"{stem}-{n}{suffixes[0]}"
    return path


def verify(doc: Drawing) -> dict:
    auditor = doc.audit()
    msp = doc.modelspace()
    ext = bbox.extents(msp)
    return {"dxf_audit_errors": len(auditor.errors), "dxf_audit_fixes": len(auditor.fixes),
            "entities": len(msp), "layers": sorted({e.dxf.layer for e in msp}),
            "extents_mm": [round(ext.size.x), round(ext.size.y)]}


def save(doc: Drawing, name: str, model: dict | None = None) -> CadArtifactResult:
    """Save the .dxf and its .svg preview; `model` (kind + dimensions) goes beside them as
    .model.json so the HUD can show the member as a 3D hologram."""
    check = verify(doc)
    path = free_path(name)
    doc.saveas(path)
    backend = svg.SVGBackend()
    cfg = config.Configuration(background_policy=config.BackgroundPolicy.WHITE,
                               color_policy=config.ColorPolicy.BLACK)
    Frontend(RenderContext(doc), backend, config=cfg).draw_layout(doc.modelspace())
    preview = path.with_suffix(".svg")
    a3 = layout.Page(420, 297, layout.Units.mm, margins=layout.Margins.all(10))
    preview.write_text(backend.get_string(a3, settings=layout.Settings(fit_page=True)),
                       encoding="utf-8")
    if model:
        path.with_suffix(".model.json").write_text(json.dumps(model), encoding="utf-8")
    return CadArtifactResult(adapter_id="autocad", success=check["dxf_audit_errors"] == 0,
                             artifact_paths=[str(path)], preview_path=str(preview),
                             preview_kind="svg", verification=check)


def reply(tool: str, make) -> ToolResult:
    """Run a drawing builder; input problems go back to Alfred as a plain explanation."""
    try:
        result = make()
    except DrawingInputError as exc:
        return ToolResult(tool_name=tool, success=False, content=f"Cannot draw it: {exc}")
    return ToolResult(tool_name=tool, success=result.success,
                      content=json.dumps(result.model_dump(mode="json")))


def num(params: dict, key: str, default: float | None = None) -> float:
    v = params.get(key, default)
    if v is None:
        raise DrawingInputError(f"'{key}' is required")
    return float(v)


NAME = {"type": "string", "description": "Short file name, e.g. 'B1_first_floor'."}


@ToolRegistry.register("cad_draw_beam")
class DrawBeamTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        n = {"type": "number"}
        return ToolSpec(
            name="cad_draw_beam",
            description=("Create an AutoCAD drawing (.dxf, plus .svg preview) of a reinforced "
                         "concrete beam: elevation and cross-section with bars, stirrups and "
                         "dimensions. Saved in CAD_Projects; does not need AutoCAD open."),
            parameters={"type": "object", "required": ["span_m", "width_mm", "depth_mm"],
                        "properties": {
                "name": NAME,
                "span_m": {**n, "description": "Span centre to centre of supports, metres."},
                "width_mm": {**n, "description": "Beam width b, mm."},
                "depth_mm": {**n, "description": "Overall depth D, mm."},
                "cover_mm": {**n, "description": "Clear cover, mm (default 25)."},
                "bottom_bars": {"type": "integer", "description": "Number of bottom bars (default 3)."},
                "bottom_dia_mm": {**n, "description": "Bottom bar diameter (default 16)."},
                "top_bars": {"type": "integer", "description": "Number of top bars (default 2)."},
                "top_dia_mm": {**n, "description": "Top bar diameter (default 12)."},
                "stirrup_dia_mm": {**n, "description": "Stirrup diameter (default 8)."},
                "stirrup_spacing_mm": {**n, "description": "Stirrup spacing (default 150)."},
                "support_mm": {**n, "description": "Support width (default 230)."}}},
            category="cad",
            timeout_seconds=60,
        )

    def execute(self, **p: Any) -> ToolResult:
        def make():
            beam = Beam(
                span=num(p, "span_m") * 1000, b=num(p, "width_mm"), D=num(p, "depth_mm"),
                cover=num(p, "cover_mm", 25),
                bottom=(int(num(p, "bottom_bars", 3)), num(p, "bottom_dia_mm", 16)),
                top=(int(num(p, "top_bars", 2)), num(p, "top_dia_mm", 12)),
                stirrup=(num(p, "stirrup_dia_mm", 8), num(p, "stirrup_spacing_mm", 150)),
                support=num(p, "support_mm", 230))
            return save(draw_beam(beam), p.get("name") or "beam", {"kind": "beam", **asdict(beam)})
        return reply("cad_draw_beam", make)


@ToolRegistry.register("cad_draw_footing")
class DrawFootingTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        n = {"type": "number"}
        return ToolSpec(
            name="cad_draw_footing",
            description=("Create an AutoCAD drawing (.dxf, plus .svg preview) of an isolated "
                         "RC footing: plan with the bottom bar mesh and a section. Saved in "
                         "CAD_Projects; does not need AutoCAD open."),
            parameters={"type": "object",
                        "required": ["length_m", "width_m", "thickness_mm", "column_a_mm", "column_b_mm"],
                        "properties": {
                "name": NAME,
                "length_m": {**n, "description": "Footing length, metres."},
                "width_m": {**n, "description": "Footing width, metres."},
                "thickness_mm": {**n, "description": "Footing thickness, mm."},
                "column_a_mm": {**n, "description": "Column size along the length, mm."},
                "column_b_mm": {**n, "description": "Column size along the width, mm."},
                "cover_mm": {**n, "description": "Clear cover, mm (default 50)."},
                "bar_dia_mm": {**n, "description": "Bar diameter both ways (default 12)."},
                "bar_spacing_mm": {**n, "description": "Bar spacing both ways (default 150)."}}},
            category="cad",
            timeout_seconds=60,
        )

    def execute(self, **p: Any) -> ToolResult:
        def make():
            bars = (num(p, "bar_dia_mm", 12), num(p, "bar_spacing_mm", 150))
            f = Footing(
                L=num(p, "length_m") * 1000, B=num(p, "width_m") * 1000, D=num(p, "thickness_mm"),
                col_a=num(p, "column_a_mm"), col_b=num(p, "column_b_mm"),
                cover=num(p, "cover_mm", 50), bars_x=bars, bars_y=bars)
            return save(draw_footing(f), p.get("name") or "footing", {"kind": "footing", **asdict(f)})
        return reply("cad_draw_footing", make)
