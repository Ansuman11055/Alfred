"""Reinforced-concrete detail drawings built with ezdxf (no AutoCAD needed). Units: millimetres.

Each draw_* function checks the input first (bars must fit with IS 456 clear spacing) and
returns an ezdxf document laid out as: views on top, a title block with notes underneath.
"""
import datetime as dt
from dataclasses import dataclass

import ezdxf
from ezdxf.document import Drawing
from ezdxf.layouts import Modelspace

LAYERS = {  # name: (AutoCAD colour index, linetype)
    "S-CONC": (7, "Continuous"),
    "S-REBAR": (1, "Continuous"),
    "S-STIRRUP": (2, "Continuous"),
    "S-DIMS": (3, "Continuous"),
    "S-TEXT": (4, "Continuous"),
    "S-CENTRE": (6, "CENTER"),
    "S-TITLE": (8, "Continuous"),
}
DISCLAIMER = "VERIFY AGAINST IS 456 / APPLICABLE CODES BEFORE ANY CONSTRUCTION USE."
MIN_GAP = 25  # mm: IS 456 cl 26.3.2, clear gap >= max(bar diameter, aggregate + 5 mm)


class DrawingInputError(ValueError):
    """The member as described cannot be detailed (e.g. bars do not fit)."""


@dataclass
class Beam:
    span: float  # centre-to-centre of supports, mm
    b: float
    D: float
    cover: float = 25
    bottom: tuple[int, float] = (3, 16)  # number of bars, diameter
    top: tuple[int, float] = (2, 12)
    stirrup: tuple[float, float] = (8, 150)  # diameter, spacing
    support: float = 230  # support (wall/column) width


@dataclass
class Footing:
    L: float  # plan length (x), mm
    B: float  # plan width (y)
    D: float  # thickness
    col_a: float  # column size along L
    col_b: float  # column size along B
    cover: float = 50
    bars_x: tuple[float, float] = (12, 150)  # bars running along L: diameter, spacing
    bars_y: tuple[float, float] = (12, 150)  # bars running along B


# ---- shared helpers -----------------------------------------------------------------------------

def new_doc() -> tuple[Drawing, Modelspace]:
    doc = ezdxf.new("R2018", setup=True, units=ezdxf.units.MM)
    for name, (color, linetype) in LAYERS.items():
        doc.layers.add(name, color=color, linetype=linetype)
    return doc, doc.modelspace()


def rect(msp, x, y, w, h, layer):
    msp.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True,
                       dxfattribs={"layer": layer})


def text(msp, s, x, y, h, align="MIDDLE_CENTER"):
    msp.add_text(s, height=h, dxfattribs={"layer": "S-TEXT"}).set_placement(
        (x, y), align=ezdxf.enums.TextEntityAlignment[align])


def dim(msp, p1, p2, base, h, vertical=False, scale=1.0):
    """Linear dimension; scale > 1 for a view drawn enlarged, so the text shows true size."""
    msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=90 if vertical else 0, dimstyle="EZDXF",
                       override={"dimtxt": h, "dimasz": h * 0.8, "dimexo": h / 2, "dimexe": h / 2,
                                 "dimgap": h / 3, "dimlfac": 1 / scale, "dimdec": 0},
                       dxfattribs={"layer": "S-DIMS"}).render()


def bar_positions(width, cover, stirrup, n, dia):
    """x of each bar centre across a width, or raise if they don't fit with the minimum gap."""
    edge = cover + stirrup + dia / 2
    if n < 1:
        raise DrawingInputError("a layer needs at least one bar")
    if n == 1:
        return [width / 2]
    gap = (width - 2 * edge - dia * (n - 1)) / (n - 1)  # clear gap between adjacent bars
    need = max(dia, MIN_GAP)
    if gap < need:
        raise DrawingInputError(
            f"{n} bars of {dia:g} mm do not fit in {width:g} mm: the clear gap would be "
            f"{gap:.0f} mm, IS 456 needs at least {need:g} mm. Use fewer or thinner bars, "
            f"two layers, or a wider member.")
    return [edge + i * (width - 2 * edge) / (n - 1) for i in range(n)]


def title_block(msp, title, notes, x, y, w, h):
    rows = [title.upper(), f"Drawn by Alfred, {dt.date.today():%d %b %Y}.  All dimensions in mm.",
            *notes, DISCLAIMER]
    height = h * (len(rows) * 1.8 + 1)
    w = max(w, max(len(r) for r in rows) * h * 0.95 + 2 * h)  # fit the longest line
    rect(msp, x, y - height, w, height, "S-TITLE")
    for i, row in enumerate(rows):
        text(msp, row, x + h, y - h * (1.5 + i * 1.8), h * (1.3 if i == 0 else 1), "MIDDLE_LEFT")


# ---- beam -----------------------------------------------------------------------------------

def draw_beam(beam: Beam, title: str = "RC beam") -> Drawing:
    b, D, c = beam.b, beam.D, beam.cover
    sd, sp = beam.stirrup
    (nb, db), (nt, dt_) = beam.bottom, beam.top
    if min(beam.span, b, D, c, sd, sp, db, dt_) <= 0:
        raise DrawingInputError("all sizes must be positive")
    if beam.span <= beam.support:
        raise DrawingInputError("the span must be longer than the support width")
    if 2 * (c + sd) + db + dt_ >= D:
        raise DrawingInputError(f"a {D:g} mm deep beam is too shallow for {c:g} mm cover and these bars")
    xs_bottom = bar_positions(b, c, sd, nb, db)
    xs_top = bar_positions(b, c, sd, nt, dt_)

    doc, msp = new_doc()
    total = beam.span + beam.support
    h = max(total, 2000) / 70  # text height scales with the drawing

    # Elevation: beam, supports, centre lines, bars, stirrups.
    rect(msp, 0, 0, total, D, "S-CONC")
    for x0 in (0, total - beam.support):
        rect(msp, x0, -3 * D / 2, beam.support, 3 * D / 2, "S-CONC")
    for xc in (beam.support / 2, total - beam.support / 2):
        msp.add_line((xc, -2 * D), (xc, D * 1.3), dxfattribs={"layer": "S-CENTRE"})
    y_bot, y_top = c + sd + db / 2, D - c - sd - dt_ / 2
    msp.add_line((c, y_bot), (total - c, y_bot), dxfattribs={"layer": "S-REBAR"})
    msp.add_line((c, y_top), (total - c, y_top), dxfattribs={"layer": "S-REBAR"})
    x, x_end = beam.support + 50, total - beam.support - 50  # first stirrup 50 mm from the face
    count = 0
    while x <= x_end + 1e-6:
        msp.add_line((x, c), (x, D - c), dxfattribs={"layer": "S-STIRRUP"})
        x, count = x + sp, count + 1
    dim(msp, (beam.support / 2, -2 * D), (total - beam.support / 2, -2 * D), (0, -2 * D - 3 * h), h)
    dim(msp, (0, 0), (0, D), (-4 * h, 0), h, vertical=True)
    text(msp, f"{nt}-Ø{dt_:g} TOP", total / 2, D + 2 * h, h)
    text(msp, f"{nb}-Ø{db:g} BOTTOM,  Ø{sd:g} STIRRUPS @ {sp:g} c/c", total / 2, -h * 1.5, h)
    text(msp, "ELEVATION", total / 2, -2 * D - 7 * h, h * 1.3)

    # Section A-A, drawn twice the size so the bars are legible.
    k = 2.0
    x0 = total + 8 * h
    rect(msp, x0, 0, b * k, D * k, "S-CONC")
    inset = (c + sd / 2) * k
    rect(msp, x0 + inset, inset, (b - 2 * c - sd) * k, (D - 2 * c - sd) * k, "S-STIRRUP")
    for xs, dia, y in ((xs_bottom, db, y_bot), (xs_top, dt_, y_top)):
        for xb in xs:
            msp.add_circle((x0 + xb * k, y * k), dia / 2 * k, dxfattribs={"layer": "S-REBAR"})
    dim(msp, (x0, 0), (x0 + b * k, 0), (x0, -3 * h), h, scale=k)
    dim(msp, (x0 + b * k, 0), (x0 + b * k, D * k), (x0 + b * k + 4 * h, 0), h, vertical=True, scale=k)
    text(msp, "SECTION A-A", x0 + b * k / 2, -7 * h, h * 1.3)

    title_block(msp, title, [
        f"Span {beam.span:g} mm c/c of supports, section {b:g} x {D:g} mm, clear cover {c:g} mm.",
        f"Bottom {nb}-Ø{db:g}, top {nt}-Ø{dt_:g}, {count} stirrups Ø{sd:g} @ {sp:g} c/c.",
    ], 0, -2 * D - 10 * h, x0 + b * k + 8 * h, h)
    return doc


# ---- isolated footing ---------------------------------------------------------------------

def bar_count(length, cover, spacing):
    return int((length - 2 * cover) // spacing) + 1


def draw_footing(f: Footing, title: str = "Isolated footing") -> Drawing:
    (dx, sx), (dy, sy) = f.bars_x, f.bars_y
    if min(f.L, f.B, f.D, f.col_a, f.col_b, f.cover, dx, sx, dy, sy) <= 0:
        raise DrawingInputError("all sizes must be positive")
    if f.col_a >= f.L or f.col_b >= f.B:
        raise DrawingInputError("the column must be smaller than the footing")
    if 2 * f.cover + dx + dy >= f.D:
        raise DrawingInputError(f"a {f.D:g} mm thick footing is too thin for {f.cover:g} mm cover")
    for dia, s in ((dx, sx), (dy, sy)):
        if s - dia < max(dia, MIN_GAP):
            raise DrawingInputError(f"Ø{dia:g} bars at {s:g} mm leave too small a gap; space them wider")
    nx = bar_count(f.B, f.cover, sx)  # bars along L, spread across B
    ny = bar_count(f.L, f.cover, sy)  # bars along B, spread across L

    doc, msp = new_doc()
    h = max(f.L, f.B, 2000) / 60

    # Plan.
    rect(msp, 0, 0, f.L, f.B, "S-CONC")
    rect(msp, (f.L - f.col_a) / 2, (f.B - f.col_b) / 2, f.col_a, f.col_b, "S-CONC")
    for i in range(nx):
        y = f.cover + i * (f.B - 2 * f.cover) / max(nx - 1, 1)
        msp.add_line((f.cover, y), (f.L - f.cover, y), dxfattribs={"layer": "S-REBAR"})
    for i in range(ny):
        x = f.cover + i * (f.L - 2 * f.cover) / max(ny - 1, 1)
        msp.add_line((x, f.cover), (x, f.B - f.cover), dxfattribs={"layer": "S-REBAR"})
    msp.add_line((-2 * h, f.B / 2), (f.L + 2 * h, f.B / 2), dxfattribs={"layer": "S-CENTRE"})
    dim(msp, (0, f.B), (f.L, f.B), (0, f.B + 3 * h), h)
    dim(msp, (f.L, 0), (f.L, f.B), (f.L + 4 * h, 0), h, vertical=True)
    text(msp, "PLAN", f.L / 2, -3 * h, h * 1.3)

    # Section X-X below the plan.
    col_h = max(f.D, 600)
    y0 = -f.D - col_h - 8 * h  # leave room for the column stub under the PLAN label
    rect(msp, 0, y0, f.L, f.D, "S-CONC")
    rect(msp, (f.L - f.col_a) / 2, y0 + f.D, f.col_a, col_h, "S-CONC")
    yb = y0 + f.cover + dx / 2
    msp.add_line((f.cover, yb), (f.L - f.cover, yb), dxfattribs={"layer": "S-REBAR"})
    for i in range(ny):
        x = f.cover + i * (f.L - 2 * f.cover) / max(ny - 1, 1)
        msp.add_circle((x, y0 + f.cover + dx + dy / 2), dy / 2, dxfattribs={"layer": "S-REBAR"})
    dim(msp, (0, y0), (f.L, y0), (0, y0 - 3 * h), h)
    dim(msp, (f.L, y0), (f.L, y0 + f.D), (f.L + 4 * h, y0), h, vertical=True)
    text(msp, "SECTION X-X", f.L / 2, y0 - 7 * h, h * 1.3)

    title_block(msp, title, [
        f"Footing {f.L:g} x {f.B:g} x {f.D:g} mm, column {f.col_a:g} x {f.col_b:g} mm, cover {f.cover:g} mm.",
        (f"Bottom mesh: {nx} bars Ø{dx:g} @ {sx:g} c/c along the length, "
         f"{ny} bars Ø{dy:g} @ {sy:g} c/c along the width."),
    ], 0, y0 - 10 * h, f.L + 8 * h, h)
    return doc
