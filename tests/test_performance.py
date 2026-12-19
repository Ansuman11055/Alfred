from voice_daemon import performance as P


def test_phrases():
    assert P.wanted("Alfred, performance mode") is True
    assert P.wanted("game mode please") is True and P.wanted("I need the PC for rendering") is True
    assert P.wanted("normal mode") is False and P.wanted("performance mode off") is False
    assert P.wanted("what is the weather") is None


def test_on_then_off(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(P, "PERF_FLAG", tmp_path / "performance_mode")
    monkeypatch.setattr(P, "hud_off", lambda: calls.append("hud off"))
    monkeypatch.setattr(P, "hud_on", lambda: calls.append("hud on"))
    monkeypatch.setattr(P, "unload_models", lambda: calls.append("unload"))
    P.set_mode(True)
    assert (tmp_path / "performance_mode").exists() and calls == ["hud off", "unload"]
    P.set_mode(False)
    assert not (tmp_path / "performance_mode").exists() and calls[-1] == "hud on"
