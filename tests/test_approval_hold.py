"""A reply that streams in while an approval question is open waits for the answer."""
import threading
import time

from voice_daemon import daemon as D


def test_reply_waits_until_the_approval_is_settled():
    d = object.__new__(D.VoiceDaemon)
    said = []
    d.speaker = type("S", (), {"say": lambda self, t: said.append(t) or True})()
    d.set_state = lambda s: None
    d.turn_id, d.t_ask, d.quiet, d.approval = 1, None, False, object()
    t = threading.Thread(target=d.speak, args=("Opening YouTube, sir.", 1))
    t.start()
    time.sleep(0.2)
    assert said == []  # still asking approve or deny
    d.approval = None
    t.join(1)
    assert said == ["Opening YouTube, sir."]


def test_a_barge_in_drops_the_held_reply():
    d = object.__new__(D.VoiceDaemon)
    d.turn_id, d.t_ask, d.quiet, d.approval = 1, None, False, object()
    t = threading.Thread(target=lambda: setattr(d, "ok", d.speak("Hello.", 1)))
    t.start()
    d.turn_id = 2
    t.join(1)
    assert d.ok is False


def test_verdict_is_said_and_state_set_before_the_reply_is_released():
    d = object.__new__(D.VoiceDaemon)
    order = []
    d.speaker = type("S", (), {"say": lambda self, t: order.append("say") or True})()
    d.drain = lambda: None
    d.set_state = lambda s: order.append(s.name)
    d.approval, d.approval_retry, d.approval_bg = type("A", (), {"id": 1})(), False, False
    d.approvals = type("St", (), {"update_status": lambda self, *a: order.append("settled")})()
    d.answer_approval("Approve.")
    assert order == ["say", "THINKING", "settled"] and d.approval is None


def test_verdict_is_spoken_and_state_set_before_the_reply_is_released():
    d = object.__new__(D.VoiceDaemon)
    order = []
    d.approval, d.approval_retry, d.approval_bg = type("A", (), {"id": 1})(), False, False
    d.speaker = type("S", (), {"say": lambda self, t: order.append("say") or True})()
    d.drain = lambda: None
    d.set_state = lambda s: order.append(s.name)
    d.approvals = type("St", (), {"update_status": lambda self, i, s: order.append("settled")})()
    d.answer_approval("Approve.")
    assert order == ["say", "THINKING", "settled"] and d.approval is None
