import json

import ezdxf
import pytest

from cad.autocad import tools
from cad.autocad.drawings import Beam, DrawingInputError, bar_positions, draw_beam


def test_bars_that_do_not_fit_are_refused_with_the_reason():
    assert len(bar_positions(300, 25, 8, 4, 16)) == 4  # gap 38 mm
    with pytest.raises(DrawingInputError, match="IS 456"):
        bar_positions(230, 25, 8, 5, 20)  # gap 16 mm < 25 mm


def test_beam_drawing_has_layers_and_no_audit_errors():
    doc = draw_beam(Beam(span=5000, b=300, D=450, bottom=(4, 16)))
    assert len(doc.audit().errors) == 0
    layers = {e.dxf.layer for e in doc.modelspace()}
    assert {"S-CONC", "S-REBAR", "S-STIRRUP", "S-DIMS", "S-TEXT", "S-TITLE"} <= layers
    circles = [e for e in doc.modelspace().query("CIRCLE")]
    assert len(circles) == 4 + 2  # bottom + top bars in section A-A


def test_tools_save_dxf_and_svg_without_overwriting(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "PROJECTS", tmp_path)
    first = json.loads(tools.DrawFootingTool().execute(
        name="F1", length_m=2, width_m=2, thickness_mm=450, column_a_mm=400, column_b_mm=400).content)
    second = json.loads(tools.DrawFootingTool().execute(
        name="F1", length_m=2, width_m=2, thickness_mm=450, column_a_mm=400, column_b_mm=400).content)
    assert first["verification"]["dxf_audit_errors"] == 0
    assert first["artifact_paths"][0].endswith("F1.dxf") and second["artifact_paths"][0].endswith("F1-2.dxf")
    assert ezdxf.readfile(second["artifact_paths"][0]) and (tmp_path / "F1-2.svg").exists()
