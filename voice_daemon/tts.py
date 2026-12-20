"""Alfred's voice: Piper (his cloned voice) or Kokoro (more natural, a little slower to start),
chosen by [voice] engine in alfred.toml; on the CPU, interruptible mid-sentence (barge-in)."""
import re
import threading
import time

import numpy as np
import sounddevice as sd
from piper_tts import PiperVoice, SynthesisConfig

from shared.vault import address, settings, use_address, vault_dir

VOICE = vault_dir() / "voices" / "piper" / "alfred.onnx"  # fallback: en_GB-alan-medium.onnx
KOKORO = vault_dir() / "voices" / "kokoro"
BLOCK = 1024  # frames per write; a stop request takes effect within ~50 ms
# A human delivery (from a reel, 2026-12-20): a breath at each comma, a touch slower than Piper's
# default. Not around "sir": "Done, sir." flows as one (the user found the beat there irritating).
PAUSE = re.compile(r"(?<=,)(?<!sir,)\s+(?!sir\b)", re.IGNORECASE)
COMMA_S = 0.18
PACE = SynthesisConfig(length_scale=1.08)


def parts(text: str) -> list[tuple[str, float]]:
    """Split a line at commas: (words, seconds of silence after them)."""
    bits = PAUSE.split(text.strip())
    return [(b, 0.0 if i == len(bits) - 1 else COMMA_S) for i, b in enumerate(bits)]


class Speaker:
    address = "sir"  # replaced in __init__ by the user's own word ([user] address)

    def __init__(self, voice_path=VOICE) -> None:
        self.voice = PiperVoice.load(str(voice_path))
        cfg = settings().get("voice", {})
        self.kokoro, self.kokoro_voice = None, cfg.get("kokoro_voice") or "bm_george"
        if cfg.get("engine") == "kokoro" and (KOKORO / "kokoro-v1.0.onnx").exists():
            from kokoro_onnx import Kokoro
            self.kokoro = Kokoro(str(KOKORO / "kokoro-v1.0.onnx"), str(KOKORO / "voices-v1.0.bin"))
        self._stop = threading.Event()
        self._lock = threading.Lock()  # one voice at a time: "Approved, sir" and the reply take turns
        self._gen = 0  # bumped by stop(), so lines still waiting for their turn are dropped too
        self.done_at = 0.0  # time.monotonic() when the last line stopped playing
        self.address = address()

    def say(self, text: str) -> bool:
        """Speak and block until done (after any line already playing). Returns False if
        interrupted by stop()."""
        gen = self._gen
        with self._lock:
            if gen != self._gen:  # stopped while waiting
                return False
            return self._play(use_address(text, self.address))

    def _play(self, text: str) -> bool:
        self._stop.clear()
        stream = None
        try:
            for words, pause in parts(text):
                for pcm, sr in self._audio(words):
                    if stream is None:
                        stream = sd.OutputStream(samplerate=sr, channels=1, dtype="int16")
                        stream.start()
                    if not self._write(stream, pcm):
                        return False
                if pause and stream is not None and not self._write(
                        stream, np.zeros(int(stream.samplerate * pause), np.int16)):
                    return False
            return not self._stop.is_set()
        finally:
            if stream is not None:
                stream.stop()
                stream.close()
            self.done_at = time.monotonic()

    def _audio(self, words: str):
        """(int16 samples, sample rate) pieces of one phrase."""
        if self.kokoro is not None:
            s, sr = self.kokoro.create(words, voice=self.kokoro_voice, speed=0.95, lang="en-gb")
            yield (np.clip(s, -1, 1) * 32767).astype(np.int16), sr
            return
        for chunk in self.voice.synthesize(words, PACE):
            yield chunk.audio_int16_array, chunk.sample_rate

    def _write(self, stream, pcm: np.ndarray) -> bool:
        for i in range(0, len(pcm), BLOCK):
            if self._stop.is_set():
                return False
            stream.write(pcm[i:i + BLOCK])
        return True

    def stop(self) -> None:
        self._gen += 1
        self._stop.set()


def _tone(*hz: float, secs: float = 0.09, level: float = 0.18) -> None:
    sr = 22050
    t = np.arange(int(sr * secs)) / sr
    env = np.sin(np.pi * t / t[-1]) * level
    sd.play(np.concatenate([env * np.sin(2 * np.pi * f * t) for f in hz]).astype(np.float32), sr)


def chime() -> None:
    """Two soft rising tones: 'I'm listening'."""
    _tone(880, 1320)


def thinking() -> None:
    """One low, quiet tone: 'heard you, working on it'."""
    _tone(523, secs=0.07, level=0.1)
