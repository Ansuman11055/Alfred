import json

from core.tools import whiteboard
from hud import telemetry


def test_board_shows_in_viewer_and_cards_panel(tmp_path, monkeypatch):
    board = tmp_path / "hud" / "whiteboard.json"
    monkeypatch.setattr(whiteboard, "BOARD", board)
    monkeypatch.setattr(telemetry, "vault_dir", lambda: tmp_path)
    import cad
    monkeypatch.setattr(cad, "PROJECTS", tmp_path / "none")
    assert whiteboard.WhiteboardTool().execute(title="Shear", lines=["τv = Vu/(b·d)"] * 12).success
    assert len(json.loads(board.read_text(encoding="utf-8"))["lines"]) == 8
    shown = telemetry.latest_cad()
    assert shown["kind"] == "board" and shown["name"] == "Shear"
    from shared import cards
    monkeypatch.setattr(cards, "vault_dir", lambda: tmp_path)
    cards.add("IS 456", "Min shear steel?", "cl. 26.5.1.6")
    got = telemetry.cards()
    assert got["due"] == 1 and got["next"][0]["q"] == "Min shear steel?"
