"""Gesture control: held commands, grab hysteresis, the face rule, and the approval decisions."""
import types

from voice_daemon import daemon as D
from voice_daemon import vision as V


def test_a_command_fires_once_after_being_held():
    h = V.Hold()
    assert h.update("thumb_up", 0.0) is None and h.update("thumb_up", 0.2) is None
    assert h.update("thumb_up", 0.31) == "thumb_up" and h.update("thumb_up", 0.9) is None  # once per hold
    assert h.update(None, 1.0) is None and h.update("thumb_up", 1.1) is None and h.update("thumb_up", 1.45) == "thumb_up"


def test_grab_has_hysteresis_and_fist_grabs():
    g = V.Grab()
    assert g.update(0.3, False) is False and g.update(0.2, False) is True
    assert g.update(0.3, False) is True and g.update(0.4, False) is False  # stays closed until clearly open
    assert g.update(0.9, True) is True


def test_face_rule():
    assert V.face_verdict([]) == "none" and V.face_verdict([0.9, 0.8]) == "many"
    assert V.face_verdict([0.5]) == "me" and V.face_verdict([0.2]) == "other"


def test_one_euro_is_steady_and_follows():
    f = V.OneEuro()
    xs = [f(0.5 + (0.002 if i % 2 else -0.002), i / 30) for i in range(30)]
    assert max(xs) - min(xs) < 0.004  # jitter damped
    for i in range(30, 60):
        x = f(0.8, i / 30)
    assert x > 0.75  # follows a real move


def make(risk="LOW", tool="file_write"):
    d = object.__new__(D.VoiceDaemon)
    d.approval = types.SimpleNamespace(id=1, payload={"risk_level": risk, "tool_name": tool})
    d.said, d.settled, d.approval_bg = [], [], False
    d.speaker = types.SimpleNamespace(say=lambda t: d.said.append(t) or True)
    d.drain, d.listen = (lambda: None), (lambda follow_up=False: d.said.append("<listen>"))
    d.set_state = lambda s: None
    d.settle_approval = lambda ok, heard: d.settled.append(ok)
    return d


def test_thumbs_up_needs_your_face_and_never_approves_high_risk():
    d = make()
    d.gesture_approval("thumb_up", "me")
    assert d.settled == [True]
    for face in ("none", "many", "other"):
        d = make()
        d.gesture_approval("thumb_up", face)
        assert d.settled == [False], face  # no face (or not yours) = deny
    d = make("HIGH")
    d.gesture_approval("thumb_up", "me")
    assert d.settled == [] and d.said[-1] == "<listen>"  # still waiting for the voice
    d = make("HIGH", "play_youtube")
    d.gesture_approval("thumb_up", "me")
    assert d.settled == [True]  # opening YouTube or an app: a thumbs-up is enough
    d = make("HIGH")
    d.gesture_approval("thumb_down", "n/a")
    assert d.settled == [False]  # anyone may deny


def test_gesture_mode_phrases():
    mode = lambda s: (D.GESTURE_MODE.search(s).group(4) or "on").lower() == "on"
    assert mode("gesture mode") and mode("gestures on") and not mode("Alfred, gestures off") and not mode("gesture mode off")
    assert not D.GESTURE_MODE.search("what are gestures in sign language")


def test_face_print_follows_slow_change_but_only_from_clear_matches():
    import numpy as np
    e = np.ones(4, np.float32) / 2
    assert V.learn(None, e, 0.40, 100.0, 0.0) is None  # passes the bar (0.363) but not clear enough to learn
    rows = V.learn(None, e, 0.60, 100.0, 0.0)
    assert rows.shape == (1, 4)
    assert V.learn(rows, e, 0.9, 110.0, 100.0) is None  # at most every 30 s
    many = np.zeros((V.LEARN_MAX, 4), np.float32)
    assert V.learn(many, e, 0.9, 200.0, 100.0).shape == (V.LEARN_MAX, 4)  # newest kept, capped
