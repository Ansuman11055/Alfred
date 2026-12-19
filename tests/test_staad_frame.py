from cad import tool_kinds
from cad.staad.tools import expected_loads, frame_layout


def test_two_bay_two_storey_frame_layout():
    nodes, cols, beams, base = frame_layout(bays=2, storeys=2, bay_m=5, storey_m=3)
    assert len(nodes) == 9 and len(cols) == 6 and len(beams) == 4
    assert base == [1, 2, 3] and nodes[9] == (10.0, 6.0, 0.0)
    assert all(nodes[b][1] == nodes[a][1] for a, b in beams.values())  # beams are horizontal
    assert all(nodes[b][1] > nodes[a][1] for a, b in cols.values())  # columns go up


def test_expected_loads_from_first_principles():
    nodes, cols, beams, _ = frame_layout(1, 1, 5, 3)
    loads = expected_loads(cols, beams, nodes, [300, 300], [300, 500], dead=10, live=4)
    # self weight: 25 kN/m3 x (0.09 m2 x 6 m + 0.15 m2 x 5 m) = 32.25 kN; + 10 x 5 = 82.25
    assert loads == {"1": 82.25, "2": 20.0, "3": 153.38}


def test_registry_gates_staad_build_as_write():
    kinds = tool_kinds()
    assert kinds["staad_build_frame"] == "write" and kinds["staad_extract_results"] == "read"


def test_new_model_never_reuses_an_existing_std_name(tmp_path, monkeypatch):
    from cad.autocad import tools
    monkeypatch.setattr(tools, "PROJECTS", tmp_path)
    (tmp_path / "frame.std").write_text("open in STAAD")
    assert tools.free_path("frame", (".std",)).name == "frame-2.std"
