"""MK III quick wins: dictation clean-up, clipboard safety, video notes link checks."""
from core.tools import clipboard, video_notes
from voice_daemon import dictation as dic


def test_basic_clean_removes_fillers_and_doubles():
    assert dic.basic_clean("um so i think we should uh meet at five") == "So i think we should meet at five."
    assert dic.basic_clean("check the the budget values?") == "Check the budget values?"


def test_polish_is_kept_only_if_it_keeps_the_words():
    assert dic.same_words("I need the report by friday", "I need the report by Friday.")
    assert not dic.same_words("I need the report by friday", "Please send the report soon.")
    assert not dic.same_words("ok", "Okay, I will do that right away for you, sir.")


def test_cleanup_falls_back_when_the_model_is_unavailable(monkeypatch):
    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("down")))
    assert dic.cleanup("um i need the the report by friday afternoon please") == "I need the report by friday afternoon please."
    assert dic.cleanup("um exactly this", exact=True) == "um exactly this"
    assert dic.EXACT.match("type exactly hello") and dic.spoken_text("type exactly hello") == "hello"


def test_copied_passwords_and_keys_are_not_read():
    for s in ("Hunter2!secret99", "sk-abcDEF1234567890xyz", "AIzaSyD-1234567890abcdef"):
        assert clipboard.looks_secret(s), s
    for s in ("Fix the grammar in this sentence please", "https://example.com/some/long/path123", "hello"):
        assert not clipboard.looks_secret(s), s


def test_video_notes_needs_a_real_link():
    r = video_notes.VideoNotesTool().execute(url="not a link")
    assert not r.success and "link" in r.content
