"""Speech to text: faster-whisper large-v3-turbo on the GPU.

On the CPU the large encoder takes ~13 s per sentence (Whisper always encodes a 30 s window),
so it runs on the RTX 5050 (~1 GB VRAM) with NVIDIA's cuBLAS/cuDNN from the voice group.
"""
import os
from pathlib import Path

import nvidia
import threading

import numpy as np

# The RTX 5050 is newer than CTranslate2's prebuilt kernels, so CUDA compiles them on first use
# (~28 s). The default 256 MB compile cache is too small to keep them; 4 GB keeps them across runs.
os.environ.setdefault("CUDA_CACHE_MAXSIZE", str(4 * 1024**3))
# CTranslate2 finds cublas64_12.dll / cudnn64_9.dll through PATH, not add_dll_directory.
for _bin in Path(next(iter(nvidia.__path__))).glob("*/bin"):
    os.environ["PATH"] = f"{_bin}{os.pathsep}{os.environ['PATH']}"

from faster_whisper import WhisperModel  # noqa: E402


NO_SPEECH_MAX = 0.6
SPOKEN = {"en", "hi"}  # the user speaks English, Hindi or Hinglish
HALLUCINATIONS = {"thank you", "thanks", "thank you very much", "thanks for watching", "you",
                  "mm-hmm", "mm", "hmm", "bye", "okay"}


class Transcriber:
    def __init__(self, model: str = "large-v3-turbo") -> None:
        try:  # offline once downloaded: no Hugging Face lookup on every start
            self.model = WhisperModel(model, device="cuda", compute_type="int8_float16",
                                      local_files_only=True)
        except Exception:  # noqa: BLE001 - not downloaded yet: fetch it once
            self.model = WhisperModel(model, device="cuda", compute_type="int8_float16")
        from shared.vault import settings  # your words (alfred.toml [voice] words), so they aren't misheard
        self.vocab = " ".join(settings().get("voice", {}).get("words", [])) or None
        self.lock = threading.Lock()  # the early transcript runs on its own thread: one at a time
        self(np.zeros(16000, np.float32))  # pay the GPU warm-up at startup, not on the first reply

    def __call__(self, audio: np.ndarray, hint: str | None = None) -> tuple[str, str]:
        """16 kHz mono float32 -> (text, language). Hindi/Hinglish come back as spoken.
        hint: words to expect (biases Whisper toward them, e.g. the wake phrase)."""
        with self.lock:
            return self._transcribe(audio, hint)

    def _transcribe(self, audio: np.ndarray, hint: str | None) -> tuple[str, str]:
        segments, info = self.model.transcribe(audio, beam_size=1, condition_on_previous_text=False,
                                               vad_filter=False, without_timestamps=True,
                                               initial_prompt=hint, hotwords=None if hint else getattr(self, "vocab", None))
        if info.language not in SPOKEN:  # short words get guessed as French, Italian...: retry as English
            segments, info = self.model.transcribe(audio, language="en", beam_size=1,
                                                   initial_prompt=hint, hotwords=None if hint else getattr(self, "vocab", None),
                                                   condition_on_previous_text=False,
                                                   vad_filter=False, without_timestamps=True)
        # Whisper invents words from near-silence ("Thank you.", "Mm-hmm."): drop segments it
        # itself rates as probably not speech, and whole utterances that are a known invention.
        text = "".join(s.text for s in segments if s.no_speech_prob < NO_SPEECH_MAX).strip()
        return ("" if text.lower().strip(" .!?,") in HALLUCINATIONS else text), info.language
