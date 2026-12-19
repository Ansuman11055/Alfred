"""Beam and column schedules from the analysed STAAD.Pro frame, drawn as a new DXF + SVG in
~/CAD_Projects (PRD FR-20). With with_bars, a DRAFT bar schedule: steel from IS 456 Annex G
(singly reinforced, rectangular), rounded to standard bars, cut lengths and weights.

The bar schedule is a draft for the engineer to check, never a design: it is stamped so."""
import math
from pathlib import Path
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from cad.autocad.drawings import MIN_GAP, new_doc, text, title_block
from cad.autocad.tools import save
from cad.staad.tools import member_forces, with_staad

FCK, FY = 25.0, 500.0  # M25 (as built), Fe500
COVER, LINK = 25.0, 8.0  # mm, IS 456 moderate exposure; assumed 8 mm links
DIAS = (12, 16, 20, 25)
DRAFT = "DRAFT - NOT FOR CONSTRUCTION - VERIFY DESIGN"


# ---- IS 456 Annex G and detailing --------------------------------------------------------

def mu_lim(b: float, d: float, fck: float = FCK, fy: float = FY) -> float:
    """Limiting moment (kN m) of a singly reinforced section, IS 456 G-1.1 (c)."""
    k = {250: 0.149, 415: 0.138, 500: 0.133}[int(fy)]
    return k * fck * b * d * d / 1e6


def ast_required(mu_knm: float, b: float, d: float, fck: float = FCK, fy: float = FY) -> float | None:
    """Tension steel (mm2) for Mu, IS 456 G-1.1 (b), with the cl. 26.5.1.1 minimum; None when
    Mu exceeds the singly reinforced limit (needs compression steel: not drafted)."""
    if mu_knm > mu_lim(b, d, fck, fy):
        return None
    r = 4.6 * mu_knm * 1e6 / (fck * b * d * d)
    ast = 0.5 * fck / fy * (1 - math.sqrt(1 - r)) * b * d
    return max(ast, 0.85 * b * d / fy)


def pick_bars(ast: float, b: float) -> tuple[int, int] | None:
    """Fewest-steel (n, dia) in one layer with ast or more that fits in width b with the
    IS 456 cl. 26.3.2 clear gap; None if one layer can't hold it."""
    room = b - 2 * (COVER + LINK)
    fits = [(n * math.pi * d * d / 4, n, d) for d in DIAS for n in (2, 3, 4)
            if n * math.pi * d * d / 4 >= ast and n * d + (n - 1) * max(d, MIN_GAP) <= room]
    return min(fits)[1:] if fits else None


def cut_length(span_mm: float, dia: float) -> float:
    """Straight bar over the c/c span less end covers, a 10 dia 90-degree leg at each end, less
    the 2 dia deduction per 90-degree bend (IS 2502 / SP 34 practice)."""
    return span_mm - 2 * COVER + 2 * 10 * dia - 2 * 2 * dia


def kg(n: int, dia: float, length_mm: float) -> float:
    return n * length_mm / 1000 * dia * dia / 162  # d^2/162 kg per m


# ---- schedules ----------------------------------------------------------------------------

def moments(r: dict) -> tuple[float, float]:
    """(sagging, hogging) magnitudes, kN m: the extreme inside the middle 70 % of the span is
    sagging, at the ends hogging. Uses where it occurs, so member direction doesn't matter."""
    sag = hog = 0.0
    for value, at in zip(r["moment_knm"], r["moment_at_m"], strict=True):
        inside = 0.15 * r["length_m"] < at < 0.85 * r["length_m"]
        if inside:
            sag = max(sag, abs(value))
        else:
            hog = max(hog, abs(value))
    return sag, hog


def schedules(members: list[dict], nodes: dict) -> tuple[list[dict], list[dict]]:
    beams = sorted((r for r in members if r["kind"] == "beam"),
                   key=lambda r: (nodes[r["nodes"][0]][1], min(nodes[n][0] for n in r["nodes"])))
    cols = sorted((r for r in members if r["kind"] == "column"),
                  key=lambda r: (min(nodes[n][0] for n in r["nodes"]), min(nodes[n][1] for n in r["nodes"])))
    floors = sorted({round(nodes[r["nodes"][0]][1], 3) for r in beams})
    storeys = sorted({round(min(nodes[n][1] for n in r["nodes"]), 3) for r in cols})
    brows, crows = [], []
    for i, r in enumerate(beams, 1):
        sag, hog = moments(r)
        brows.append({"mark": f"B{i}", "member": r["member"], "floor": floors.index(round(nodes[r["nodes"][0]][1], 3)) + 1,
                      "span_m": r["length_m"], "b": r["b_mm"], "D": r["d_mm"], "sag": round(sag, 1),
                      "hog": round(hog, 1), "V": round(max(map(abs, r["shear_kn"])), 1)})
    for i, r in enumerate(cols, 1):
        crows.append({"mark": f"C{i}", "member": r["member"],
                      "storey": storeys.index(round(min(nodes[n][1] for n in r["nodes"]), 3)) + 1,
                      "b": r["b_mm"], "D": r["d_mm"], "P": round(max(map(abs, r["axial_kn"])), 1),
                      "M": round(max(map(abs, r["moment_knm"])), 1)})
    return brows, crows


def bar_schedule(brows: list[dict], fck: float = FCK, fy: float = FY) -> tuple[list[dict], list[str]]:
    """Draft BBS rows (bottom bars for sagging, top bars for hogging) and the beams left out."""
    rows, skipped = [], []
    for b in brows:
        d = b["D"] - (COVER + LINK + 8)  # effective depth, assuming 16 mm bars
        for face, mu in (("bottom", b["sag"]), ("top", b["hog"])):
            ast = ast_required(mu, b["b"], d, fck, fy)
            bars = pick_bars(ast, b["b"]) if ast is not None else None
            if bars is None:
                skipped.append(f"{b['mark']} {face}: " + (
                    "Mu over the singly reinforced limit" if ast is None else "needs two layers"))
                continue
            n, dia = bars
            cut = cut_length(b["span_m"] * 1000, dia)
            rows.append({"bar": f"{b['mark']}-{face[0].upper()}", "face": face, "dia": dia, "n": n,
                         "ast_req": round(ast), "ast_prov": round(n * math.pi * dia * dia / 4),
                         "cut_mm": round(cut), "kg": round(kg(n, dia, cut), 1)})
    return rows, skipped


# ---- drawing -----------------------------------------------------------------------------

def grid(msp, x: float, y: float, head: list[str], rows: list[list[Any]], widths: list[float], h: float = 3.5) -> float:
    """A text table with its top-left at (x, y); returns the y below it."""
    for row_i, row in enumerate([head, *rows]):
        cx = x
        for cell, w in zip(row, widths, strict=True):
            text(msp, str(cell), cx + 1.5, y - row_i * 2.2 * h, h, "TOP_LEFT")
            cx += w
        if row_i == 0:
            msp.add_line((x, y - 1.6 * h), (cx, y - 1.6 * h), dxfattribs={"layer": "S-TITLE"})
    return y - (len(rows) + 1) * 2.2 * h - 2 * h


def draw(model: str, nodes: dict, members: list[dict], brows, crows, bbs=None, skipped=()):
    doc, msp = new_doc()
    xs, ys = [v[0] for v in nodes.values()], [v[1] for v in nodes.values()]
    s = min(200 / ((max(xs) - min(xs)) or 1), 120 / ((max(ys) - min(ys)) or 1))
    P = lambda n: ((nodes[n][0] - min(xs)) * s, (nodes[n][1] - min(ys)) * s)
    marks = {r["member"]: r["mark"] for r in brows + crows}
    text(msp, "KEY PLAN (ELEVATION)", 0, 140, 5, "BOTTOM_LEFT")
    for r in members:
        (x1, y1), (x2, y2) = P(r["nodes"][0]), P(r["nodes"][1])
        msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": "S-CONC"})
        text(msp, marks.get(r["member"], ""), (x1 + x2) / 2 + 3, (y1 + y2) / 2 + 3, 3.5, "BOTTOM_LEFT")
    y = -15
    text(msp, "BEAM SCHEDULE (factored case)", 0, y, 5, "BOTTOM_LEFT")
    y = grid(msp, 0, y - 4, ["MARK", "FLOOR", "SPAN m", "b x D mm", "+M kNm", "-M kNm", "V kN"],
             [[b["mark"], b["floor"], b["span_m"], f"{b['b']} x {b['D']}", b["sag"], b["hog"], b["V"]] for b in brows],
             [22, 24, 26, 38, 28, 28, 24])
    text(msp, "COLUMN SCHEDULE (factored case)", 0, y, 5, "BOTTOM_LEFT")
    y = grid(msp, 0, y - 4, ["MARK", "STOREY", "b x D mm", "P kN", "M kNm"],
             [[c["mark"], c["storey"], f"{c['b']} x {c['D']}", c["P"], c["M"]] for c in crows],
             [22, 28, 38, 30, 30])
    notes = [f"From {model}. +M sagging, -M hogging (magnitudes)."]
    if bbs is not None:
        text(msp, "BAR BENDING SCHEDULE - " + DRAFT, 0, y, 5, "BOTTOM_LEFT")
        y = grid(msp, 0, y - 4, ["BAR", "FACE", "DIA", "No.", "Ast req", "Ast prov", "CUT mm", "kg"],
                 [[r["bar"], r["face"], r["dia"], r["n"], r["ast_req"], r["ast_prov"], r["cut_mm"], r["kg"]] for r in bbs],
                 [26, 30, 18, 18, 30, 32, 30, 22])
        text(msp, f"TOTAL {sum(r['kg'] for r in bbs):.1f} kg.  Not drafted: {', '.join(skipped) or 'none'}.", 0, y, 3.5, "BOTTOM_LEFT")
        y -= 12
        notes += [f"Bars: IS 456 Annex G, M{FCK:g}/Fe{FY:g}, d = D - {COVER + LINK + 8:g}, cover {COVER:g}, links and shear steel NOT designed.",
                  "Cut length = span - 2 cover + 2 x 10 dia legs - 2 x 2 dia bend deductions. " + DRAFT]
    title_block(msp, "Member schedule" + (" with draft BBS" if bbs is not None else ""), notes, 0, y, 200, 3.5)
    return doc


@ToolRegistry.register("cad_member_schedule")
class MemberScheduleTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="cad_member_schedule",
            description=("From the analysed STAAD.Pro frame: draw beam and column schedules with a "
                         "key plan as a new DXF + SVG in CAD_Projects. with_bars=true adds a DRAFT "
                         "bar bending schedule (IS 456 Annex G steel, standard bars, cut lengths, "
                         "kg), stamped not for construction. Shear links are not designed."),
            parameters={"type": "object", "properties": {
                "load_case": {"type": "integer", "description": "Factored case (default 3)."},
                "with_bars": {"type": "boolean"},
                "fy": {"type": "integer", "enum": [415, 500], "description": "Steel grade (default 500)."}}},
            category="cad", timeout_seconds=180)

    def execute(self, **p: Any) -> ToolResult:
        def build(staad):
            geo = staad.Geometry
            nodes = {n: geo.GetNodeCoordinates(n) for n in geo.GetNodeList()}
            members = member_forces(staad, int(p.get("load_case") or 3))
            brows, crows = schedules(members, nodes)
            bbs, skipped = bar_schedule(brows, fy=float(p.get("fy") or FY)) if p.get("with_bars") else (None, [])
            model = staad.GetSTAADFile()
            result = save(draw(model, nodes, members, brows, crows, bbs, skipped),
                          f"{Path(model).stem}-schedule")
            return {"dxf": result.artifact_paths[0], "svg": result.preview_path,
                    "beams": len(brows), "columns": len(crows),
                    "bars_kg": round(sum(r["kg"] for r in bbs), 1) if bbs else None,
                    "not_drafted": skipped, "audit_errors": result.verification.get("dxf_audit_errors")}
        return with_staad("cad_member_schedule", build)

