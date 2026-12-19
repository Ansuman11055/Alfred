import numpy as np

from voice_daemon.clap import SR, ClapDetector

rng = np.random.default_rng(0)


def room(seconds):
    return rng.normal(0, 0.003, int(SR * seconds))


def clap():  # 15 ms broadband burst, fast decay
    n = int(SR * 0.015)
    return rng.normal(0, 0.6, n) * np.exp(-np.arange(n) / (n / 4))


def knock():  # 80 Hz thud, slow decay: what a desk knock mostly is
    n = int(SR * 0.12)
    t = np.arange(n) / SR
    return 0.8 * np.sin(2 * np.pi * 80 * t) * np.exp(-t / 0.03)


def run(signal):
    det, pcm = ClapDetector(), (np.clip(signal, -1, 1) * 32767).astype(np.int16)
    return any(det.process(pcm[i:i + 1280]) for i in range(0, len(pcm), 1280))


def seq(*parts):
    return np.concatenate([room(1.0), *parts, room(0.5)])


def test_double_clap_fires():
    assert run(seq(clap(), room(0.25), clap()))


def test_quiet_headset_claps_fire():
    # Headset-level claps, 500 ms apart, starting mid-hop so the attack straddles two 10 ms hops.
    def quiet(s):
        return rng.normal(0, 0.0003, int(SR * s))
    assert run(np.concatenate([quiet(1.005), clap() * 0.08, quiet(0.5), clap() * 0.08, quiet(0.5)]))


def test_single_clap_does_not_fire():
    assert not run(seq(clap(), room(1.0)))


def test_claps_too_far_apart_do_not_fire():
    assert not run(seq(clap(), room(0.9), clap()))


def test_double_desk_knock_rejected():
    assert not run(seq(knock(), room(0.25), knock()))


def syllable():  # 150 ms voiced burst with a sharp onset, like "Hey" or "Jar-"
    n = int(SR * 0.15)
    t = np.arange(n) / SR
    return 0.5 * np.sin(2 * np.pi * 220 * t) * np.sin(2 * np.pi * 900 * t) * np.minimum(1, t / 0.005)


def test_speech_syllables_rejected():
    assert not run(seq(syllable(), room(0.1), syllable(), room(0.15), syllable()))
