"""Is this the user speaking? Wake phrase and approvals only count in the user's own voice, so a TV,
another person or Alfred's own voice can't wake him or approve an action. Offline: a WeSpeaker
ResNet34 model through sherpa-onnx, compared with the user's "wake up Alfred" recordings."""
import logging
import wave
from pathlib import Path

import numpy as np

from shared.vault import vault_dir

log = logging.getLogger("alfred.voice.id")
MODEL = vault_dir() / "models" / "speaker" / "wespeaker_en_voxceleb_resnet34_LM.onnx"
ENROLLED = vault_dir() / "models" / "speaker" / "me.npy"
SAMPLES = vault_dir() / "voice_samples" / "positive"
# Measured: the user's own clips score 0.46-0.62, Alfred's two Piper voices at most 0.10.
THRESHOLD = 0.35


class VoiceId:
    def __init__(self) -> None:
        self.ex = self.me = None
        if not MODEL.exists():
            log.warning("no speaker model at %s: voice ID is off", MODEL)
            return
        import sherpa_onnx
        self.ex = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(MODEL), num_threads=2))
        if ENROLLED.exists():
            self.me = np.atleast_2d(np.load(ENROLLED))  # one row per recording (older files: one mean)
        elif clips := sorted(SAMPLES.glob("*.wav")):
            self.me = self.enroll(clips)
        else:
            log.warning("no recordings in %s to learn the user's voice: voice ID is off", SAMPLES)

    def embed(self, audio: np.ndarray, rate: int = 16000) -> np.ndarray:
        s = self.ex.create_stream()
        s.accept_waveform(rate, audio.astype(np.float32))
        s.input_finished()
        e = np.array(self.ex.compute(s))
        return e / np.linalg.norm(e)

    def enroll(self, clips: list[Path]) -> np.ndarray:
        embs = []
        for p in clips:
            with wave.open(str(p)) as w:
                pcm = np.frombuffer(w.readframes(w.getnframes()), np.int16) / 32768
                embs.append(self.embed(pcm, w.getframerate()))
        me = np.array(embs)  # kept per clip: a headset and the laptop mic sound different
        np.save(ENROLLED, me)
        log.info("learned the user's voice from %d clips", len(clips))
        return me

    def score(self, audio: np.ndarray) -> float | None:
        """Similarity to the user's voice, or None when voice ID is off."""
        if self.me is None:
            return None
        # The best 3 matches: a phrase only has to sound like the clips from the same mic.
        sims = np.sort(self.me @ self.embed(audio))[::-1]
        return float(np.mean(sims[:3]))

    def __call__(self, audio: np.ndarray) -> bool:
        """16 kHz mono float32 -> is it the user? True when voice ID is off (missing model or clips)."""
        s = self.score(audio)
        if s is not None and s < THRESHOLD:
            log.info("not the user's voice (score %.2f)", s)
        return s is None or s >= THRESHOLD
