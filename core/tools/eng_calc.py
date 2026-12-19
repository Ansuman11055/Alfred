"""eng_calc: exact engineering arithmetic, so Alfred never guesses numbers the small model would get
wrong: section properties, rebar areas and weights, IS 875 (Part 5) load combinations, units."""
import math
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

# Factor to the base unit of each kind: force N, moment N·mm, stress N/mm², length mm.
UNITS = {
    "n": ("force", 1), "kn": ("force", 1e3), "mn": ("force", 1e6), "kgf": ("force", 9.80665), "tf": ("force", 9806.65),
    "nmm": ("moment", 1), "knm": ("moment", 1e6), "nm": ("moment", 1e3), "tfm": ("moment", 9.80665e6),
    "mpa": ("stress", 1), "n/mm2": ("stress", 1), "kn/m2": ("stress", 1e-3), "kpa": ("stress", 1e-3),
    "psi": ("stress", 0.00689476), "ksi": ("stress", 6.89476), "gpa": ("stress", 1e3),
    "mm": ("length", 1), "cm": ("length", 10), "m": ("length", 1e3), "in": ("length", 25.4), "ft": ("length", 304.8),
}


def rect(b: float, d: float) -> dict:
    return {"area_mm2": b * d, "I_mm4": b * d**3 / 12, "Z_mm3": b * d**2 / 6, "r_mm": d / math.sqrt(12)}


def circle(dia: float) -> dict:
    return {"area_mm2": math.pi * dia**2 / 4, "I_mm4": math.pi * dia**4 / 64, "Z_mm3": math.pi * dia**3 / 32,
            "r_mm": dia / 4}


def bars(dia: float, count: int = 1, length_m: float = 1.0) -> dict:
    one = math.pi * dia**2 / 4
    return {"area_each_mm2": one, "area_total_mm2": one * count,
            "weight_kg": dia**2 / 162 * length_m * count}  # d²/162 kg per metre, the IS rule of thumb


def combos(dl: float, ll: float = 0.0, wl: float = 0.0) -> dict:
    """IS 875 (Part 5) limit-state combinations; wind taken both ways."""
    out = {"1.5(DL+LL)": 1.5 * (dl + ll)}
    if wl:
        out |= {"1.2(DL+LL+WL)": 1.2 * (dl + ll + wl), "1.2(DL+LL-WL)": 1.2 * (dl + ll - wl),
                "1.5(DL+WL)": 1.5 * (dl + wl), "1.5(DL-WL)": 1.5 * (dl - wl),
                "0.9DL+1.5WL": 0.9 * dl + 1.5 * wl, "0.9DL-1.5WL": 0.9 * dl - 1.5 * wl}
    worst = max(out, key=lambda k: abs(out[k]))
    return {**out, "governing": f"{worst} = {out[worst]:.3g}"}


def convert(value: float, frm: str, to: str) -> float:
    a, b = UNITS.get(frm.lower().replace(" ", "").replace("²", "2")), UNITS.get(to.lower().replace(" ", "").replace("²", "2"))
    if not a or not b or a[0] != b[0]:
        raise ValueError(f"can't convert {frm} to {to}")
    return value * a[1] / b[1]


def num(v: float) -> str:
    return f"{v:.4g}" if abs(v) >= 1e6 or abs(v) < 100 else f"{v:,.0f}"


def fmt(d: dict) -> str:
    return "; ".join(f"{k} = {num(v)}" if isinstance(v, float | int) else f"{k}: {v}" for k, v in d.items())


@ToolRegistry.register("eng_calc")
class EngCalcTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="eng_calc",
            description=("Exact engineering arithmetic; use it instead of working numbers out yourself. kind: "
                         "'rect' (b, d in mm), 'circle' (dia mm), 'bars' (dia mm, count, length_m: area and "
                         "weight), 'combos' (dl, ll, wl: IS 875 load combinations), 'convert' (value, from, to; "
                         "units N kN kgf tf, kNm Nmm, MPa N/mm2 kN/m2 psi, mm cm m in ft)."),
            parameters={"type": "object", "required": ["kind"], "properties": {
                "kind": {"type": "string", "enum": ["rect", "circle", "bars", "combos", "convert"]},
                "b": {"type": "number"}, "d": {"type": "number"}, "dia": {"type": "number"},
                "count": {"type": "integer"}, "length_m": {"type": "number"},
                "dl": {"type": "number"}, "ll": {"type": "number"}, "wl": {"type": "number"},
                "value": {"type": "number"}, "from": {"type": "string"}, "to": {"type": "string"}}},
            category="engineering", timeout_seconds=5)

    def execute(self, **p: Any) -> ToolResult:
        n = lambda k, default=None: float(p[k]) if p.get(k) not in (None, "") else default
        try:
            kind = str(p.get("kind"))
            if kind == "rect":
                out = fmt(rect(n("b"), n("d")))
            elif kind == "circle":
                out = fmt(circle(n("dia")))
            elif kind == "bars":
                out = fmt(bars(n("dia"), int(n("count", 1)), n("length_m", 1.0)))
            elif kind == "combos":
                out = fmt(combos(n("dl"), n("ll", 0.0), n("wl", 0.0)))
            elif kind == "convert":
                out = f"{n('value'):g} {p['from']} = {convert(n('value'), str(p['from']), str(p['to'])):.6g} {p['to']}"
            else:
                raise ValueError(f"unknown kind '{kind}'")
        except (TypeError, ValueError, KeyError) as exc:
            return ToolResult(tool_name="eng_calc", success=False, content=f"Can't calculate that: {exc}")
        return ToolResult(tool_name="eng_calc", content=out)
