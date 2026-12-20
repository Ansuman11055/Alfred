import wave

import numpy as np

from voice_daemon import lecture as L


def test_phrases():
    assert L.START.search("Alfred, record this lecture") and L.START.search("start recording the class")
    assert L.STOP.search("stop recording") and L.STOP.search("the lecture is over")
    assert not L.START.search("what is the record temperature in Perth")


def test_recorder_writes_a_wav(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "FOLDER", tmp_path)
    r = L.Recorder("test")
    for _ in range(10):
        assert r.write(np.ones(1280, np.int16))
    path = r.stop()
    with wave.open(str(path)) as w:
        assert w.getframerate() == 16000 and w.getnframes() == 12800


def test_cards_from_a_chatty_answer():
    got = L.cards_from('Sure! Here you go: [{"q": "What is v?", "a": "Final velocity"}, {"q": ""}] Hope it helps')
    assert got == [{"q": "What is v?", "a": "Final velocity"}]
    assert L.cards_from("no json here") == []


def test_latex_becomes_plain_symbols():
    assert L.plain(r"$\tau_v = V_u / B \times D$") == "τv = Vu / B × D"
    assert L.plain(r"$\tau_v \text{ must never exceed } \tau_{c-max}$") == "τv must never exceed τc-max"
    assert L.plain(r"$A_{sv} \ge 0.4$") == "Asv ≥ 0.4"


def test_card_answers_keep_their_json_braces(monkeypatch):
    """The LaTeX cleaner strips { }: card JSON must come back raw (found 2026-12-20: 0 cards made)."""
    answer = '```json\n[{"q": "What is v?", "a": "Final velocity"}]\n```'
    resp = type("R", (), {"raise_for_status": lambda self: None, "json": lambda self: {"message": {"content": answer}}})()
    monkeypatch.setattr(L.httpx, "post", lambda *a, **k: resp)
    assert L.cards_from(L.ask("m", "x", raw=True)) == [{"q": "What is v?", "a": "Final velocity"}]
