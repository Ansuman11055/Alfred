from voice_daemon import dictation as d


def test_spoken_text():
    assert d.spoken_text("Type this: see you at five.") == "see you at five."
    assert d.spoken_text("Alfred, type hello world") == "hello world"
    assert d.spoken_text("write down beam B2 needs 4T16") == "beam B2 needs 4T16"
    assert d.spoken_text("What type of steel is Fe500?") is None
    assert d.spoken_text("type") is None


def test_never_types_into_a_terminal(monkeypatch):
    sent = []
    monkeypatch.setattr(d, "focused_app", lambda: "powershell.exe")
    monkeypatch.setattr(d.ctypes.windll.user32, "SendInput", lambda *a: sent.append(a))
    try:
        d.type_text("rm -rf /")
        raise AssertionError("typed into a terminal")
    except PermissionError:
        pass
    assert sent == []
