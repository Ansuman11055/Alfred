
from cad.staad.report import checks, print_pdf, report_html

DATA = {
    "model": "C:/x/frame.std", "case": 3, "primaries": [1, 2],
    "cases": {1: "DEAD", 2: "LIVE", 3: "1.5 (DEAD + LIVE)"},
    "nodes": {1: [0, 0, 0], 2: [5, 0, 0], 3: [0, 3, 0], 4: [5, 3, 0]}, "supports": [1, 2],
    "members": [
        {"member": 1, "kind": "column", "nodes": [1, 3], "length_m": 3, "b_mm": 300, "d_mm": 450,
         "axial_kn": [0, 233.4], "shear_kn": [-10, 10], "moment_knm": [-20, 15], "moment_at_m": [0, 3]},
        {"member": 2, "kind": "column", "nodes": [2, 4], "length_m": 3, "b_mm": 300, "d_mm": 450,
         "axial_kn": [0, 233.4], "shear_kn": [-10, 10], "moment_knm": [-20, 15], "moment_at_m": [0, 3]},
        {"member": 3, "kind": "beam", "nodes": [3, 4], "length_m": 5, "b_mm": 300, "d_mm": 450,
         "axial_kn": [-5, 0], "shear_kn": [-90, 90], "moment_knm": [-60, 45], "moment_at_m": [0, 2.5],
         "service_sag_mm": 21.0}],
    "reactions": {1: {1: [0, 50, 0, 0, 0, 0], 2: [0, 50, 0, 0, 0, 0]},
                  2: {1: [0, 25, 0, 0, 0, 0], 2: [0, 25, 0, 0, 0, 0]},
                  3: {1: [0, 112.5, 0, 0, 0, 0], 2: [0, 112.5, 0, 0, 0, 0]}},
    "expected_kn": {"1": 100.0, "2": 50.0, "3": 230.0},
    "status": "completed without warnings", "warnings": [], "errors": [],
}


def test_checks_flag_deflection_and_equilibrium_gaps():
    defl, eq = checks(DATA)
    assert defl == [[3, 5, 21.0, 20.0, "EXCEEDS"]]  # 5000 / 250 = 20 mm
    assert [r[-1] for r in eq] == ["OK", "OK", "CHECK (2.2 % apart)"]  # 225 vs 230


def test_unknown_applied_load_is_said_not_guessed():
    _, eq = checks({**DATA, "expected_kn": {}})
    assert all(r[3] == "-" and "not known" in r[4] for r in eq)


def test_report_has_every_section_and_escapes_text():
    page = report_html({**DATA, "warnings": ["<b>beam 3 unstable</b>"]})
    for heading in ("1. Geometry", "2. Materials", "3. Load cases", "4. Support reactions",
                    "5. Member forces", "6. Checks", "to be checked by the engineer"):
        assert heading in page
    assert "&lt;b&gt;beam 3 unstable" in page and "<b>beam 3 unstable" not in page
    assert "Checks needing attention: 2" in page
    assert "Equilibrium not checked" in report_html({**DATA, "expected_kn": {}})


def test_prints_a_pdf(tmp_path):
    page = tmp_path / "r.html"
    page.write_text(report_html(DATA), encoding="utf-8")
    print_pdf(page, tmp_path / "r.pdf")
    assert (tmp_path / "r.pdf").read_bytes()[:5] == b"%PDF-"
