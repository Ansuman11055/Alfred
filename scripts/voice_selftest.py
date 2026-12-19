"""Drive the real voice loop with synthetic speech instead of the mic (Phase 2 gate helper).

Piper speaks a question (the wake word is triggered directly: the "hey jarvis" model does not
recognise Piper's voice, so the wake word itself is tested live with a person); the frames go through the same on_frame() path the
microphone uses. Alfred's spoken output is captured instead of played. Needs the Alfred server.

    uv run python scripts/voice_selftest.py "What is two plus two?"
Prints JSON: wake detected, transcript, reply, latency_ms (end of speech -> first spoken clause).
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.schemas.events import AssistantState  # noqa: E402
from voice_daemon import daemon as D  # noqa: E402


def speech(d: D.VoiceDaemon, text: str) -> np.ndarray:
    pcm = np.concatenate([c.audio_int16_array for c in d.speaker.voice.synthesize(text)])
    return resample_poly(pcm.astype(np.float32), 160, 441).astype(np.int16)


def frames(a: np.ndarray):
    a = np.concatenate([a, np.zeros((-len(a)) % D.FRAME, np.int16)])
    return [a[i:i + D.FRAME] for i in range(0, len(a), D.FRAME)]


def main(question: str, voice_turn: bool = False, d: "D.VoiceDaemon | None" = None) -> dict:
    """Pass d to reuse one daemon (and its loaded models) across several questions."""
    d = d or D.VoiceDaemon()
    out: dict = {"wake": False, "spoken": []}
    first = {}

    def fake_say(text: str) -> bool:  # capture instead of playing
        chunks = iter(d.speaker.voice.synthesize(text))
        head = next(chunks, None)
        first.setdefault("t", time.perf_counter())  # Piper's first audio chunk is ready
        # Take as long as the real speaker would: the next question comes after Alfred finishes.
        time.sleep(sum(len(c.audio_int16_array) / c.sample_rate
                       for c in ([head] if head else []) + list(chunks)))
        out["spoken"].append(text)
        return True

    d.speaker.say = fake_say
    D.chime = D.thinking = lambda: None
    on_wake, end_utterance = D.VoiceDaemon.on_wake.__get__(d), D.VoiceDaemon.end_utterance.__get__(d)
    d.on_wake = lambda src: (out.__setitem__("wake", src), on_wake(src))
    d.end_utterance = lambda: (out.__setitem__("t_end", time.perf_counter()), end_utterance())
    d.standby()
    silence = np.zeros(int(D.SR * 0.5), np.int16)
    audio = np.concatenate([silence, speech(d, "Hey Jarvis."), silence]) if voice_turn else silence
    for f in frames(audio):
        d.on_frame(f)
    if not voice_turn:
        d.on_wake("test")
    for f in frames(np.concatenate([speech(d, question), np.zeros(int(D.SR * 1.2), np.int16)])):
        d.on_frame(f)
        time.sleep(0.005)
    deadline = time.time() + 60
    while time.time() < deadline and d.state != AssistantState.LISTENING:
        time.sleep(0.05)
    time.sleep(0.2)
    if "t_end" in out and "t" in first:
        # t_end is when the pause was confirmed; the user stopped END_SILENCE_S earlier.
        out["latency_ms"] = round((first["t"] - out.pop("t_end")) * 1000 + D.END_SILENCE_S * 1000)
    out["transcript"] = next((h["content"] for h in d.history if h["role"] == "user"), "")
    out["reply"] = " ".join(out.pop("spoken"))
    return out


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1] if len(sys.argv) > 1 else "What is two plus two?"),
                     ensure_ascii=False))
