"""A pause mid-sentence sends the first half; the user's next words barge in. Both halves must
reach Alfred as one question, and the first words of the second half must not be lost."""
from collections import deque

import numpy as np

from voice_daemon import daemon as D


class VAD:
    def __init__(self, probs):
        self.probs = iter(probs)

    def predict(self, f, frame_size):
        return next(self.probs)

    def reset_states(self):
        pass


def make(probs):
    d = object.__new__(D.VoiceDaemon)
    d.vad, d.wake, d.state = VAD(probs), None, D.AssistantState.THINKING
    d.barge, d.recent, d.carry, d.turn_id = deque(maxlen=D.BARGE_WINDOW), deque(maxlen=8), "", 1
    d.history = [{"role": "user", "content": "Ask Gemini to write a PDF on"}]
    d.speaker = type("S", (), {"stop": lambda self: None, "done_at": 0.0})()
    d.set_state = lambda s: setattr(d, "state", s)
    d.approval, d.sent, d.asked_mono = None, [], D.time.monotonic()  # just asked: a pause
    d.end_utterance = lambda: d.sent.append(len(d.utter))
    return d


def test_barge_in_keeps_its_first_words_and_continues():
    d = make([0.9] * 3 + [0.9] * 5 + [0.0] * 10)
    for _ in range(18):
        d.on_frame(np.zeros(D.FRAME, np.int16))
        if d.sent:
            break
    assert d.carry == "Ask Gemini to write a PDF on"  # first half kept to be joined
    assert d.sent and d.sent[0] >= 3 + 5  # the 3 barge frames are part of the second half


def test_first_half_answered_if_nothing_follows(monkeypatch):
    d = make([])
    d.carry, d.state = "Ask Gemini to write a PDF on", D.AssistantState.LISTENING
    d.utter, d.heard_speech, d.listen_limit = [], False, 20
    d.listen_started = 0.0
    monkeypatch.setattr(D.time, "monotonic", lambda: 25.0)
    d.vad = VAD([0.0])
    asked = []
    d.reply = lambda text, turn: asked.append(text)
    monkeypatch.setattr(D.threading, "Thread", lambda target, args, daemon: type(
        "T", (), {"start": lambda self: target(*args)})())
    d.on_frame(np.zeros(D.FRAME, np.int16))
    assert asked == ["Ask Gemini to write a PDF on"] and d.carry == ""


def test_speech_long_after_asking_is_a_new_request_not_a_second_half():
    d = make([0.9] * 3 + [0.0] * 10)
    d.asked_mono = D.time.monotonic() - 20  # Gemini has been working for 20 s
    for _ in range(13):
        d.on_frame(np.zeros(D.FRAME, np.int16))
    assert d.carry == "" and d.history[-1]["content"] == "Ask Gemini to write a PDF on"


def test_on_speakers_a_clap_interrupts_him_but_his_own_voice_does_not(monkeypatch):
    monkeypatch.setattr(D, "headphones_active", lambda: False)
    d = make([0.9] * 10)
    d.state, d.history = D.AssistantState.SPEAKING, []
    d.listen = lambda follow_up=False: d.set_state(D.AssistantState.LISTENING)
    claps = iter([False] * 6 + [True])
    d.clap = type("C", (), {"process": lambda self, f: next(claps)})()
    for _ in range(6):  # loud speech (his voice) alone: no interrupt
        d.on_frame(np.zeros(D.FRAME, np.int16))
    assert d.state == D.AssistantState.SPEAKING
    d.on_frame(np.zeros(D.FRAME, np.int16))  # double clap
    assert d.state == D.AssistantState.LISTENING and d.turn_id == 2 and d.utter == []


def test_on_speakers_his_echo_right_after_a_line_is_not_the_user(monkeypatch):
    monkeypatch.setattr(D, "headphones_active", lambda: False)
    d = make([0.9] * 10)
    d.history = []
    d.speaker.done_at = D.time.monotonic()  # he just finished a sentence; the room still rings
    for _ in range(6):
        d.on_frame(np.zeros(D.FRAME, np.int16))
    assert d.state == D.AssistantState.THINKING and d.turn_id == 1  # not a barge-in
    d.speaker.done_at -= D.ECHO_TAIL_S  # later, the same speech is the user
    for _ in range(4):
        d.on_frame(np.zeros(D.FRAME, np.int16))
    assert d.turn_id == 2


def test_listening_skips_his_echo_before_the_answer(monkeypatch):
    monkeypatch.setattr(D, "headphones_active", lambda: False)
    d = make([0.9] * 3)
    d.state, d.utter, d.heard_speech = D.AssistantState.LISTENING, [], False
    d.speaker.done_at = D.time.monotonic()
    d.on_frame(np.zeros(D.FRAME, np.int16))
    assert d.utter == [] and not d.heard_speech
