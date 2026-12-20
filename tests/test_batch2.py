from datetime import datetime

from shared import tasks
from voice_daemon import checkin
from voice_daemon import daemon as D


def test_background_phrases():
    for said in ("Research Python 3.14 changes and tell me when it's done", "make the trip report in the background",
                 "check my email, get back to me when it is done"):
        assert D.BACKGROUND.search(said), said
        assert "done" not in D.BACKGROUND.sub(" ", said) and "background" not in D.BACKGROUND.sub(" ", said)
    assert not D.BACKGROUND.search("Is the report done?")


def test_task_store(tmp_path, monkeypatch):
    monkeypatch.setattr(tasks, "vault_dir", lambda: tmp_path)
    tid = tasks.add("research tides")
    assert [t["id"] for t in tasks.running()] == [tid] and tasks.unannounced() == []
    tasks.finish(tid, "Found three sources.")
    assert tasks.running() == [] and tasks.unannounced()[0]["result"] == "Found three sources."
    tasks.mark_announced(tid)
    assert tasks.unannounced() == []


def test_checkin_sentence_and_quiet_hours():
    assert checkin.compose(0, [], 0) == ""
    assert checkin.compose(2, ["Structures lecture"], 3) == \
        "Sir, Structures lecture starts soon, 2 new important emails and 3 revision cards are due."
    assert checkin.quiet(datetime(2026, 12, 19, 23, 30)) and checkin.quiet(datetime(2026, 12, 19, 6, 0))
    assert not checkin.quiet(datetime(2026, 12, 19, 14, 0))
    now = datetime(2026, 12, 19, 14, 0)
    assert checkin.soon([{"start": "14:20", "title": "Lab"}, {"start": "15:30", "title": "Late"},
                         {"start": "all day", "title": "Holiday"}], now) == ["Lab"]


def test_first_sentences():
    assert D.first_sentences("**Done.** Three sources found. Extra detail here.") == "Done. Three sources found."


def test_background_request_is_routed_not_answered_inline():
    d = object.__new__(D.VoiceDaemon)
    d.approval, started, replied = None, [], []
    d.start_background = started.append
    d.reply = lambda text, turn: replied.append(text)
    d.turn_id = 0
    d.act("Research Python 3.14 changes and tell me when it's done", None)
    assert started == ["Research Python 3.14 changes"] and replied == []
