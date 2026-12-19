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
    assert float(np.max(vid.me @ vid.embed(his, pv.config.sample_rate))) < V.THRESHOLD


def test_a_phrase_matches_the_clips_from_its_own_mic():
    vid = object.__new__(V.VoiceId)
    head, laptop = np.eye(4)[0], np.eye(4)[1]  # two mics give two different voice prints
    vid.me = np.array([head, head, head, laptop, laptop, laptop])
    vid.embed = lambda audio: laptop
    assert vid.score(None) > 0.99  # the laptop clips vouch for a laptop phrase
    vid.embed = lambda audio: np.eye(4)[2]
    assert vid.score(None) < 0.01
