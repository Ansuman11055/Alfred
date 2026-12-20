"""Two lines spoken at once (the approval answer and the reply) must take turns, not overlap."""
import threading
import time
import types

import numpy as np

from voice_daemon import tts


def test_two_lines_take_turns_and_stop_drops_waiting_lines(monkeypatch):
    playing, overlap = [0], [False]

    class Stream:
        samplerate = 22050
        def __init__(self, **_): pass
        def start(self): playing[0] += 1; overlap[0] |= playing[0] > 1
        def write(self, _): time.sleep(0.01)
        def stop(self): playing[0] -= 1
        def close(self): pass
    monkeypatch.setattr(tts.sd, "OutputStream", Stream)
    sp = object.__new__(tts.Speaker)
    sp._stop, sp._lock, sp._gen, sp.kokoro = threading.Event(), threading.Lock(), 0, None
    chunk = types.SimpleNamespace(sample_rate=22050, audio_int16_array=np.zeros(tts.BLOCK * 5, np.int16))
    sp.voice = types.SimpleNamespace(synthesize=lambda text, cfg=None: [chunk])
    t = [threading.Thread(target=sp.say, args=(s,)) for s in ("Approved, sir.", "I have opened YouTube.")]
    for x in t: x.start()
    for x in t: x.join()
    assert not overlap[0]
    first = threading.Thread(target=sp.say, args=("long",)); first.start(); time.sleep(0.005)
    second = []
    w = threading.Thread(target=lambda: second.append(sp.say("queued"))); w.start(); time.sleep(0.005)
    sp.stop(); first.join(); w.join()
    assert second == [False]  # a line still waiting when stop() came is not spoken
