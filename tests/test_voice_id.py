import wave

import numpy as np
import pytest

from voice_daemon import voice_id as V


@pytest.mark.skipif(not (V.MODEL.exists() and V.SAMPLES.exists()), reason="speaker model or recordings missing")
def test_user_accepted_alfreds_own_voice_rejected():
    vid = V.VoiceId()
    with wave.open(str(min((V.SAMPLES.parent / "negative").glob("*.wav")))) as w:
        mine = np.frombuffer(w.readframes(w.getnframes()), np.int16) / 32768
    assert vid(mine)
    from piper_tts import PiperVoice
    pv = PiperVoice.load(str(V.vault_dir() / "voices" / "piper" / "alfred.onnx"))
    his = np.concatenate([c.audio_int16_array for c in pv.synthesize("Approve.")]) / 32768
    assert float(vid.embed(his, pv.config.sample_rate) @ vid.me) < V.THRESHOLD
