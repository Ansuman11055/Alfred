import json
from pathlib import Path

from hud import telemetry

WEB = Path(__file__).resolve().parents[1] / "hud" / "web"


def test_tools_light_the_right_agent_node():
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


def test_board_closes_with_close_it(tmp_path, monkeypatch):
    from core.tools import whiteboard
    monkeypatch.setattr(whiteboard, "BOARD", tmp_path / "hud" / "whiteboard.json")
    monkeypatch.setattr(telemetry, "vault_dir", lambda: tmp_path)
    assert telemetry.board() is None
    whiteboard.show("Motion", ["v = u + a·t"])
    assert telemetry.board()["lines"] == ["v = u + a·t"]
    whiteboard.close()
    assert telemetry.board() is None
