"""Instant answers and the early transcript (experimental)."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import numpy as np

from voice_daemon import lines as quick_lines
from voice_daemon import daemon as D
from voice_daemon import quick


def test_quick_answers_only_the_plain_questions():
    now = datetime(2026, 12, 20, 0, 5)
    assert quick.answer("What's the time?", now) == "It's 12:05 AM, sir."
    assert quick.answer("Alfred, what time is it", now).startswith("It's 12:05")
    assert quick.answer("What is today's date?", now) == "It's Sunday, the 20 December 2026, sir."
    assert quick.answer("How are you?", now) and quick.answer("Are you there?", now) in quick_lines.LINES["are_you_there"]
    assert quick.answer("What time is it in London?", now) is None  # the brain knows time zones
    assert quick.answer("How are you planning the slab reinforcement for the second floor today", now) is None
    assert quick.answer("Open YouTube", now) is None


class VAD:
    def __init__(self, probs): self.probs = iter(probs)
    def predict(self, f, frame_size): return next(self.probs)
    def reset_states(self): pass


def test_early_transcript_is_used_and_dropped_if_speech_resumes():
    calls = []
    d = object.__new__(D.VoiceDaemon)
    d.vad, d.wake, d.state, d.turn_id = VAD([0.9] * 4 + [0.0] * 5 + [0.9] * 2 + [0.0] * 10), None, D.AssistantState.LISTENING, 1
    d.utter, d.heard_speech, d.silence_s, d.listen_started, d.listen_limit = [], False, 0.0, D.time.monotonic(), 6
    d.speaker = type("S", (), {"done_at": 0.0})()
    d.carry, d.spec, d.early = "", None, ThreadPoolExecutor(1)
    d.stt = lambda audio: (calls.append(len(audio)) or ("hello there", "en"))
    heard = []
    d.act = lambda text, audio: heard.append(text)
    d.emit = lambda **k: None
    for _ in range(21):
        d.on_frame(np.zeros(D.FRAME, np.int16))
        if heard:
            break
    assert heard == ["hello there"]
    # the first early transcript (after the 4 frames) was dropped when speech came back; the
    # second one covered all the speech and was used, so no fresh transcription was needed
    assert len(calls) == 2 and calls[1] > calls[0]


def test_media_phrases(monkeypatch):
    pressed = []
    monkeypatch.setattr(quick.ctypes, "windll", type("W", (), {"user32": type("U", (), {
        "keybd_event": staticmethod(lambda k, *a: pressed.append(k))})()})())
    for said, key in (("Pause.", 0xB3), ("play the music", 0xB3), ("Next song", 0xB0), ("previous track", 0xB1)):
        pressed.clear()
        assert quick.media(said) and pressed[0] == key, said
    assert not quick.media("play lo-fi music on YouTube") and not quick.media("pause the render in Blender and save")
