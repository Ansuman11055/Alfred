import json
from pathlib import Path

from hud import telemetry

WEB = Path(__file__).resolve().parents[1] / "hud" / "web"


def test_tools_light_the_right_agent_node():
    assert telemetry.agent_of("staad_build_frame") == "STAAD"
    assert telemetry.agent_of("cad_draw_beam") == "CAD"
    assert telemetry.agent_of("research") == "SCOUT"
    assert telemetry.agent_of("memory_manage") == "MEMORY"
    assert telemetry.agent_of("delete_item") == "ALFRED"


def test_config_only_names_panels_that_exist():
    config = json.loads((WEB / "config.json").read_text(encoding="utf-8"))
    app = (WEB / "app.js").read_text(encoding="utf-8")
    for name in config["left"] + config["right"] + config["bottom"]:
        assert f"  {name}: d =>" in app, f"panel '{name}' is listed but not defined in app.js"


def test_every_collector_is_callable_with_its_interval():
    for name, (fn, every) in telemetry.COLLECTORS.items():
        assert callable(fn) and every > 0, name


def test_latest_cad_prefers_the_newest_and_reads_frames(tmp_path, monkeypatch):
    import os

    import cad
    monkeypatch.setattr(cad, "PROJECTS", tmp_path)
    monkeypatch.setattr(telemetry, "vault_dir", lambda: tmp_path / "vault")  # no real whiteboard
    (tmp_path / "B1.svg").write_text("<svg/>")
    frame = tmp_path / "F1.std.frame.json"
    frame.write_text(json.dumps({"name": "F1", "nodes": {}, "members": {}}))
    os.utime(tmp_path / "B1.svg", (1, 1))  # the drawing is older than the frame
    got = telemetry.latest_cad()
    assert got["kind"] == "frame" and got["name"] == "F1"
    os.utime(frame, (0, 0))
    assert telemetry.latest_cad()["url"] == "/cad/B1.svg"


def test_hologram_shows_the_asked_design_then_closes(tmp_path, monkeypatch):
    import os

    import cad
    from core.tools import whiteboard
    monkeypatch.setattr(cad, "PROJECTS", tmp_path)
    monkeypatch.setattr(telemetry, "vault_dir", lambda: tmp_path / "vault")
    monkeypatch.setattr(whiteboard, "HOLOGRAM", tmp_path / "vault" / "hud" / "hologram.json")
    (tmp_path / "Beam_B2.svg").write_text("<svg/>")
    (tmp_path / "Footing_F1.svg").write_text("<svg/>")
    os.utime(tmp_path / "Beam_B2.svg", (1, 1))  # the footing is newer
    assert whiteboard.HologramTool().execute(action="show", name="beam B2").success
    got = telemetry.latest_cad()
    assert got["name"] == "Beam_B2" and got["called"]
    assert whiteboard.HologramTool().execute(action="close").success
    assert telemetry.latest_cad() is None
    assert not whiteboard.HologramTool().execute(action="show", name="slab S9").success


def test_a_drawing_with_dimensions_becomes_a_3d_model(tmp_path, monkeypatch):
    import cad
    from cad.autocad.tools import DrawBeamTool
    monkeypatch.setattr(cad, "PROJECTS", tmp_path)
    monkeypatch.setattr("cad.autocad.tools.PROJECTS", tmp_path, raising=False)
    monkeypatch.setattr(telemetry, "vault_dir", lambda: tmp_path / "vault")
    assert DrawBeamTool().execute(span_m=6, width_mm=250, depth_mm=500, name="B9").success
    got = telemetry.latest_cad()
    assert got["model"]["kind"] == "beam" and got["model"]["span"] == 6000 and got["model"]["bottom"] == [3, 16]
