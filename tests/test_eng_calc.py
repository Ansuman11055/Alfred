import math

import pytest

from core.tools import eng_calc as e


def test_sections_and_bars():
    r = e.rect(230, 450)
    assert r["area_mm2"] == 103500 and math.isclose(r["I_mm4"], 1.7465625e9)
    assert math.isclose(e.circle(300)["area_mm2"], 70685.8, rel_tol=1e-5)
    b = e.bars(16, count=4, length_m=5.206)
    assert math.isclose(b["area_total_mm2"], 804.25, rel_tol=1e-4)
    assert round(b["weight_kg"], 1) == 32.9  # matches the schedule test (4T16, 5206 mm)


def test_combos_and_convert():
    c = e.combos(20, 10, 15)
    assert c["1.5(DL+LL)"] == 45 and math.isclose(c["1.2(DL+LL+WL)"], 54) and c["governing"].startswith("1.2(DL+LL+WL)")
    assert c["0.9DL-1.5WL"] == pytest.approx(-4.5)
    assert e.convert(10, "kN", "kgf") == pytest.approx(1019.716, rel=1e-6)
    assert e.convert(25, "N/mm2", "kN/m2") == pytest.approx(25000)
    with pytest.raises(ValueError):
        e.convert(1, "kN", "mm")


def test_tool_errors_are_plain():
    assert not e.EngCalcTool().execute(kind="rect", b=230).success
    assert "area_mm2 = 103,500" in e.EngCalcTool().execute(kind="rect", b=230, d=450).content
