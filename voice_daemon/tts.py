"""Alfred's voice: Piper on the CPU, interruptible mid-sentence (barge-in)."""
import threading

import numpy as np
import sounddevice as sd
from piper_tts import PiperVoice

from shared.vault import vault_dir

VOICE = vault_dir() / "voices" / "piper" / "alfred.onnx"  # fallback: en_GB-alan-medium.onnx
BLOCK = 1024  # frames per write; a stop request takes effect within ~50 ms


class Speaker:
    def __init__(self, voice_path=VOICE) -> None:
        self.voice = PiperVoice.load(str(voice_path))
        self._stop = threading.Event()

    def say(self, text: str) -> bool:
        """Speak and block until done. Returns False if interrupted by stop()."""
        self._stop.clear()
        stream = None
        try:
            for chunk in self.voice.synthesize(text):
                if stream is None:
                    stream = sd.OutputStream(samplerate=chunk.sample_rate, channels=1, dtype="int16")
                    stream.start()
                pcm = chunk.audio_int16_array
                for i in range(0, len(pcm), BLOCK):
                    if self._stop.is_set():
                        return False
                    stream.write(pcm[i:i + BLOCK])
            return not self._stop.is_set()
        finally:
            if stream is not None:
                stream.stop()
                stream.close()

    def stop(self) -> None:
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
