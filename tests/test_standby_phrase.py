import numpy as np

from voice_daemon import daemon as D


class FakeVAD:
    def __init__(self, probs):
        self.probs = iter(probs)

    def predict(self, f, frame_size):
        return next(self.probs)


def run(probs, text="Wake up, Alfred.", woken_once=False, replies=None):
    d = object.__new__(D.VoiceDaemon)
    d.woken_once, d.turn_id, d.approval = woken_once, 0, None
    d.reply = lambda text, turn: (replies if replies is not None else []).append(text)
    d.phrase, d.phrase_speech, d.phrase_silence = [], 0, 0.0
    d.vad, heard, woke = FakeVAD(probs), [], []
    d.stt = lambda audio, hint=None: (heard.append(len(audio)) or text, "en")
    d.on_wake = woke.append
    d.is_user = lambda audio: True
    for _ in probs:
        d.standby_phrase(np.zeros(D.FRAME, np.int16))
    return heard, woke


def test_short_phrase_then_pause_wakes():
    heard, woke = run([0.0] * 10 + [0.9] * 12 + [0.0] * 7)
    assert woke == ["stt"]
    assert heard == [(4 + 12 + 7) * D.FRAME]  # 320 ms lead-in, the phrase, the pause


def test_other_words_do_not_wake():
    assert run([0.9] * 12 + [0.0] * 7, text="Wake up, Alex.")[1] == []
    assert run([0.9] * 12 + [0.0] * 7, text="Alfred, wake up!")[1] == ["stt"]


def test_long_talk_and_clicks_are_not_transcribed():
    # 3.2 s of talk: the first 2.5 s are dropped unheard, only the short tail is transcribed
    assert run([0.9] * 40 + [0.0] * 7)[0] == [(40 - 32 + 7) * D.FRAME]
    assert run([0.9] * 2 + [0.0] * 7)[0] == []   # 0.16 s: a click, not a phrase


def test_conversation_survives_a_short_standby_only(monkeypatch):
    d = object.__new__(D.VoiceDaemon)
    d.last_wake, d.turn_id, d.carry, d.approval = 0.0, 0, "", None
    d.speaker = type("S", (), {"stop": lambda self: None})()
    d.emit = d.set_state = lambda *a, **k: None
    d.listen = lambda: None
    d.vad = type("V", (), {"reset_states": lambda self: None})()
    monkeypatch.setattr(D, "chime", lambda: None)
    d.history = [{"role": "user", "content": "size a footing"}]
    clock = [1000.0]
    monkeypatch.setattr(D.time, "monotonic", lambda: clock[0])
    d.standby()
    clock[0] += 300  # 5 min later: same conversation
    d.on_wake("stt")
    assert d.history
    d.standby()
    clock[0] += D.KEEP_CONVERSATION_S + 1  # over 10 min: a fresh start
    d.on_wake("stt")
    assert d.history == []


def test_name_alone_wakes_only_after_the_first_wake(monkeypatch):
    monkeypatch.setattr(D.threading, "Thread", lambda target, args, daemon: type(
        "T", (), {"start": lambda self: target(*args)})())
    assert run([0.9] * 12 + [0.0] * 7, text="Alfred.")[1] == []  # first wake needs the full phrase
    assert run([0.9] * 12 + [0.0] * 7, text="Alfred.", woken_once=True)[1] == ["name"]
    replies = []
    assert run([0.9] * 30 + [0.0] * 7, text="Alfred, open Chrome.", woken_once=True, replies=replies)[1] == ["name"]
    assert replies == ["open Chrome"]  # 2.4 s command heard whole and sent straight on
    assert run([0.9] * 12 + [0.0] * 7, text="Stand down, Alfred.", woken_once=True)[1] == []
