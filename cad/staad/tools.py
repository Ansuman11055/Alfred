"""Alfred's STAAD.Pro tools, through Bentley's openstaadpy (OpenSTAAD over COM). They need STAAD.Pro
running. Units are metres and kilonewtons throughout.

staad_build_frame makes a new model (it replaces what STAAD shows, so the gateway asks first);
analysis and the read tools never change the model's input."""
import json
import math
from typing import Any

import pythoncom
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from cad.autocad.tools import NAME, free_path

METRE, KILONEWTON = 4, 5  # OpenSTAAD unit codes
GLOBAL_Y = 5  # member load direction code (1-3 local, 4-6 global X/Y/Z)
# M25 concrete per IS 456 / IS 875 in kN and m: E = 5000 sqrt(fck) MPa, 25 kN/m3. STAAD's own
# CONCRETE is 23.56 kN/m3 (150 pcf), which left the equilibrium check 1.8 % off.
CONCRETE = "CONCRETE_M25"
CONCRETE_KN_M3, E_M25, NU = 25.0, 25.0e6, 0.17
DEAD, LIVE = 0, 1  # load type codes
STATUS = {-1: "terminated", 0: "general error", 1: "in progress", 2: "completed without warnings",
          3: "completed with warnings", 4: "completed with errors", 5: "not performed"}


class StaadUnavailable(RuntimeError):
    pass


def connect():
    from openstaadpy import os_analytical
    try:
        staad = os_analytical.connect()
    except Exception as exc:  # comtypes raises its own COMError types
        raise StaadUnavailable("STAAD.Pro is not running; open it first") from exc
    if staad is None:
        raise StaadUnavailable("STAAD.Pro is not running; open it first")
    return staad


def with_staad(tool: str, action) -> ToolResult:
    pythoncom.CoInitialize()  # tools run on worker threads
    try:
        return ToolResult(tool_name=tool, content=json.dumps(action(connect()), default=float))
    except StaadUnavailable as exc:
        return ToolResult(tool_name=tool, success=False, content=str(exc))
    except Exception as exc:  # noqa: BLE001 - OpenSTAAD/COM errors go back to Alfred as text
        return ToolResult(tool_name=tool, success=False,
                          content=f"STAAD.Pro refused the request: {exc}. If a dialog is open there, close it.")
    finally:
        pythoncom.CoUninitialize()


def frame_layout(bays: int, storeys: int, bay_m: float, storey_m: float):
    """Nodes {id: (x, y, 0)} and members {id: (n1, n2)} of a 2D frame in the X-Y plane, plus
    which members are columns and which are beams, and the base nodes."""
    nodes, cols, beams = {}, {}, {}
    nid = lambda i, j: j * (bays + 1) + i + 1  # i = grid line, j = level
    for j in range(storeys + 1):
        for i in range(bays + 1):
            nodes[nid(i, j)] = (i * bay_m, j * storey_m, 0.0)
    m = 0
    for j in range(storeys):
        for i in range(bays + 1):
            m += 1
            cols[m] = (nid(i, j), nid(i, j + 1))
    for j in range(1, storeys + 1):
        for i in range(bays):
            m += 1
            beams[m] = (nid(i, j), nid(i + 1, j))
    base = [nid(i, 0) for i in range(bays + 1)]
    return nodes, cols, beams, base


def sidecar(model_path: str):
    """<model>.std.frame.json: what the HUD's CAD viewer draws (PRD FR-15)."""
    from pathlib import Path
    return Path(f"{model_path}.frame.json")


def save_frame(model_path: str, **fields) -> None:
    """Merge fields into the model's frame file (geometry at build, results after analysis)."""
    path = sidecar(model_path)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data.update(fields, name=sidecar(model_path).name.removesuffix(".std.frame.json"))
    path.write_text(json.dumps(data, default=float), encoding="utf-8")


def summary(staad) -> dict:
    geo, load = staad.Geometry, staad.Load
    cases = list(load.GetPrimaryLoadCaseNumbers() or [])
    return {"file": staad.GetSTAADFile(), "nodes": geo.GetNodeCount(),
            "members": geo.GetMemberCount(), "supports": list(staad.Support.GetSupportNodes() or []),
            "load_cases": {c: load.GetLoadCaseTitle(c) for c in cases}}


@ToolRegistry.register("staad_get_model_summary")
class ModelSummaryTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="staad_get_model_summary",
                        description="What model is open in STAAD.Pro: file, node and member counts, "
                                    "supports and load cases.",
                        parameters={"type": "object", "properties": {}}, category="cad",
                        timeout_seconds=30)

    def execute(self, **p: Any) -> ToolResult:
        return with_staad("staad_get_model_summary", summary)


@ToolRegistry.register("staad_build_frame")
class BuildFrameTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        n = {"type": "number"}
        return ToolSpec(
            name="staad_build_frame",
            description=("Build a new 2D reinforced concrete portal frame in STAAD.Pro and save it "
                         "in CAD_Projects: fixed or pinned bases, rectangular concrete columns and "
                         "beams, a DEAD case (self weight + beam load), a LIVE case and a "
                         "1.5 x (DEAD + LIVE) combination; M25 concrete (IS 456, 25 kN/m3). Then use "
                         "staad_run_analysis and staad_extract_results."),
            parameters={"type": "object",
                        "required": ["bays", "storeys", "bay_width_m", "storey_height_m"],
                        "properties": {
                "name": NAME,
                "bays": {"type": "integer", "description": "Number of bays (1-10)."},
                "storeys": {"type": "integer", "description": "Number of storeys (1-10)."},
                "bay_width_m": {**n, "description": "Bay width, metres."},
                "storey_height_m": {**n, "description": "Storey height, metres."},
                "column_mm": {"type": "array", "items": n,
                              "description": "Column [width, depth] in mm (default [300, 450])."},
                "beam_mm": {"type": "array", "items": n,
                            "description": "Beam [width, depth] in mm (default [300, 450])."},
                "dead_kn_m": {**n, "description": "Extra dead load on beams, kN/m (default 15)."},
                "live_kn_m": {**n, "description": "Live load on beams, kN/m (default 10)."},
                "supports": {"type": "string", "enum": ["fixed", "pinned"],
                             "description": "Base supports (default fixed)."}}},
            category="cad",
            timeout_seconds=120,
        )

    def execute(self, **p: Any) -> ToolResult:
        bays, storeys = int(p.get("bays", 0)), int(p.get("storeys", 0))
        bay, height = float(p.get("bay_width_m", 0)), float(p.get("storey_height_m", 0))
        col = [float(v) for v in (p.get("column_mm") or [300, 450])]
        beam = [float(v) for v in (p.get("beam_mm") or [300, 450])]
        dead, live = float(p.get("dead_kn_m", 15)), float(p.get("live_kn_m", 10))
        if not (1 <= bays <= 10 and 1 <= storeys <= 10) or min(bay, height, *col, *beam) <= 0:
            return ToolResult(tool_name="staad_build_frame", success=False,
                              content="Need 1-10 bays and storeys and positive sizes.")
        path = free_path(p.get("name") or "frame", (".std",))
        nodes, cols, beams, base = frame_layout(bays, storeys, bay, height)

        def build(staad):
            staad.NewSTAADFile(str(path), METRE, KILONEWTON)
            staad.SetInputUnits(METRE, KILONEWTON)
            geo, prop, sup, load = staad.Geometry, staad.Property, staad.Support, staad.Load
            for i, (x, y, z) in nodes.items():
                geo.CreateNode(i, x, y, z)
            for i, (a, b) in {**cols, **beams}.items():
                geo.CreateBeam(i, a, b)
            # Columns: depth along local Y is in the frame plane; beams likewise.
            col_prop = prop.CreatePrismaticRectangleProperty(col[1] / 1000, col[0] / 1000)
            beam_prop = prop.CreatePrismaticRectangleProperty(beam[1] / 1000, beam[0] / 1000)
            prop.AssignBeamProperty(list(cols), col_prop)
            prop.AssignBeamProperty(list(beams), beam_prop)
            prop.CreateIsotropicMaterialProperties(CONCRETE, E_M25, NU, E_M25 / (2 * (1 + NU)),
                                                   CONCRETE_KN_M3, 1.0e-5, 0.05)
            prop.AssignMaterialToMember(CONCRETE, list(cols) + list(beams))
            support = sup.CreateSupportPinned() if p.get("supports") == "pinned" else sup.CreateSupportFixed()
            sup.AssignSupportToNode(base, support)
            load.SetLoadActive(load.CreateNewPrimaryLoadEx2("DEAD", DEAD, 1))
            load.AddSelfWeightInXYZ(2, -1.0)  # 2 = global Y
            load.AddMemberUniformForce(list(beams), GLOBAL_Y, -dead, 0.0, 0.0, 0.0)
            load.SetLoadActive(load.CreateNewPrimaryLoadEx2("LIVE", LIVE, 2))
            load.AddMemberUniformForce(list(beams), GLOBAL_Y, -live, 0.0, 0.0, 0.0)
            load.CreateNewLoadCombination("1.5 (DEAD + LIVE)", 3)
            load.AddLoadAndFactorToCombination(3, 1, 1.5)
            load.AddLoadAndFactorToCombination(3, 2, 1.5)
            staad.Command.PerformAnalysis(0)
            staad.SaveModel(True)
            out = summary(staad)
            out["expected_vertical_load_kn"] = expected_loads(cols, beams, nodes, col, beam, dead, live)
            save_frame(str(path), nodes={i: xy[:2] for i, xy in nodes.items()},
                       members={**cols, **beams}, supports=base,
                       expected=out["expected_vertical_load_kn"])
            return out
        return with_staad("staad_build_frame", build)


def length(nodes, a, b) -> float:
    (x1, y1, _), (x2, y2, _) = nodes[a], nodes[b]
    return math.hypot(x2 - x1, y2 - y1)


def expected_loads(cols, beams, nodes, col, beam, dead, live) -> dict:
    """Total vertical load per case, from first principles, for the equilibrium check."""
    beam_len = sum(length(nodes, *m) for m in beams.values())
    col_len = sum(length(nodes, *m) for m in cols.values())
    self_wt = CONCRETE_KN_M3 * (col[0] * col[1] * col_len + beam[0] * beam[1] * beam_len) / 1e6
    d, li = self_wt + dead * beam_len, live * beam_len
    return {"1": round(d, 2), "2": round(li, 2), "3": round(1.5 * (d + li), 2)}


@ToolRegistry.register("staad_run_analysis")
class RunAnalysisTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="staad_run_analysis",
                        description="Run the analysis of the model open in STAAD.Pro and report "
                                    "whether it finished cleanly. Does not change the model.",
                        parameters={"type": "object", "properties": {}}, category="cad",
                        timeout_seconds=300)

    def execute(self, **p: Any) -> ToolResult:
        def run(staad):
            staad.SaveModel(True)
            code = staad.AnalyzeEx(1, 1, 1)  # silent, hidden, wait
            return {"status": STATUS.get(code, code), "ok": code in (2, 3), "file": staad.GetSTAADFile()}
        return with_staad("staad_run_analysis", run)


@ToolRegistry.register("staad_extract_results")
class ExtractResultsTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="staad_extract_results",
            description=("After analysis: support reactions, largest bending moment and shear "
                         "(with member), largest node displacement, and an equilibrium check "
                         "(sum of vertical reactions against the applied load). Units kN, kN m, mm."),
            parameters={"type": "object", "properties": {
                "load_case": {"type": "integer",
                              "description": "Load case number (default 3, the 1.5 (DEAD + LIVE) combination)."}}},
            category="cad", timeout_seconds=120)

    def execute(self, **p: Any) -> ToolResult:
        case = int(p.get("load_case") or 3)

        def results(staad):
            geo, out = staad.Geometry, staad.Output
            reactions = {n: [round(v, 2) for v in out.GetSupportReactions(n, case)]
                         for n in staad.Support.GetSupportNodes()}
            moment = shear = (0.0, None)
            for m in geo.GetBeamList():
                mn, _, mx, _ = out.GetMinMaxBendingMoment(m, "MZ", case)[:4]
                sn, _, sx, _ = out.GetMinMaxShearForce(m, "FY", case)[:4]
                if max(abs(mn), abs(mx)) > abs(moment[0]):
                    moment = (mn if abs(mn) > abs(mx) else mx, m)
                if max(abs(sn), abs(sx)) > abs(shear[0]):
                    shear = (sn if abs(sn) > abs(sx) else sx, m)
            # OpenSTAAD returns displacements in metres (base units), whatever STAAD displays.
            moves = {n: [1000 * v for v in out.GetNodeDisplacements(n, case)[:2]] for n in geo.GetNodeList()}
            disp = max((math.hypot(*xy), n) for n, xy in moves.items())
            total = round(sum(r[1] for r in reactions.values()), 2)
            model = staad.GetSTAADFile()
            if sidecar(model).exists():  # a frame Alfred built: add what the viewer shows
                expected = json.loads(sidecar(model).read_text(encoding="utf-8")).get("expected", {})
                save_frame(model, case=case, disp_mm=moves, max_moment_member=moment[1],
                           max_moment_knm=round(moment[0], 2), sum_reactions_kn=total,
                           applied_kn=expected.get(str(case)))
            return {"load_case": case, "support_reactions_fx_fy_fz_mx_my_mz": reactions,
                    "sum_vertical_reaction_kn": total,
                    "max_moment_knm": round(moment[0], 2), "max_moment_member": moment[1],
                    "max_shear_kn": round(shear[0], 2), "max_shear_member": shear[1],
                    "max_displacement_mm": round(disp[0], 3), "at_node": disp[1]}
        return with_staad("staad_extract_results", results)


@ToolRegistry.register("staad_get_frame_geometry")
class FrameGeometryTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="staad_get_frame_geometry",
                        description="Nodes (x, y, z in m), members (start and end node) and supports "
                                    "of the open STAAD.Pro model, for drawing or checking it.",
                        parameters={"type": "object", "properties": {}}, category="cad",
                        timeout_seconds=60)

    def execute(self, **p: Any) -> ToolResult:
        def geometry(staad):
            geo = staad.Geometry
            return {"nodes": {n: geo.GetNodeCoordinates(n) for n in geo.GetNodeList()},
                    "members": {m: geo.GetMemberIncidence(m) for m in geo.GetBeamList()},
                    "supports": list(staad.Support.GetSupportNodes())}
        return with_staad("staad_get_frame_geometry", geometry)



def is_column(nodes: dict, a: int, b: int) -> bool:
    (x1, y1, z1), (x2, y2, z2) = nodes[a], nodes[b]
    return abs(y2 - y1) > 1e-6 and math.hypot(x2 - x1, z2 - z1) < 1e-6


def r2(v: float) -> float:
    return round(v, 2) + 0.0  # + 0.0 turns -0.0 into 0.0


def member_forces(staad, case: int) -> list[dict]:
    """Per member: kind, nodes, length, section b x d (mm) and the extreme axial, shear and
    moment for one load case (kN, kN m), with where along the member they occur (m)."""
    geo, out, prop = staad.Geometry, staad.Output, staad.Property
    nodes = {n: geo.GetNodeCoordinates(n) for n in geo.GetNodeList()}
    rows = []
    for m in geo.GetBeamList():
        a, b = geo.GetMemberIncidence(m)
        width, depth = prop.GetBeamProperty(m)[:2]
        ax, sh, mz = (out.GetMinMaxAxialForce(m, case), out.GetMinMaxShearForce(m, "FY", case),
                      out.GetMinMaxBendingMoment(m, "MZ", case))
        rows.append({
            "member": m, "kind": "column" if is_column(nodes, a, b) else "beam", "nodes": [a, b],
            "length_m": round(geo.GetBeamLength(m), 3),
            "b_mm": round(width * 1000), "d_mm": round(depth * 1000),
            "axial_kn": [r2(ax[0]), r2(ax[2])], "shear_kn": [r2(sh[0]), r2(sh[2])],
            "moment_knm": [r2(mz[0]), r2(mz[2])],
            "moment_at_m": [round(mz[1], 3), round(mz[3], 3)]})
    return rows


@ToolRegistry.register("staad_member_forces")
class MemberForcesTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="staad_member_forces",
                        description=("After analysis: a table of every member (column or beam, "
                                     "length, section) with its min and max axial force, shear and "
                                     "bending moment for a load case. Units kN, kN m, m, mm."),
                        parameters={"type": "object", "properties": {
                            "load_case": {"type": "integer",
                                          "description": "Load case number (default 3, the 1.5 (DEAD + LIVE) combination)."}}},
                        category="cad", timeout_seconds=120)

    def execute(self, **p: Any) -> ToolResult:
        case = int(p.get("load_case") or 3)
        return with_staad("staad_member_forces", lambda staad: member_forces(staad, case))
