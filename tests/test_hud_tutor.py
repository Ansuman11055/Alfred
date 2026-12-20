import json

from core.tools import whiteboard
from hud import telemetry


def test_board_shows_in_viewer_and_cards_panel(tmp_path, monkeypatch):
    board = tmp_path / "hud" / "whiteboard.json"
    monkeypatch.setattr(whiteboard, "BOARD", board)
    monkeypatch.setattr(telemetry, "vault_dir", lambda: tmp_path)
    assert whiteboard.WhiteboardTool().execute(title="Motion", lines=["v = u + a·t"] * 12).success
    assert len(json.loads(board.read_text(encoding="utf-8"))["lines"]) == 8
    shown = telemetry.board()
    assert shown["name"] == "Motion"
    from shared import cards
    monkeypatch.setattr(cards, "vault_dir", lambda: tmp_path)
    cards.add("Physics", "Unit of force?", "newton")
    got = telemetry.cards()
    assert got["due"] == 1 and got["next"][0]["q"] == "Unit of force?"
