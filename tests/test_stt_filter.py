from types import SimpleNamespace as NS

from voice_daemon.stt import Transcriber


def run(*segments, lang="en"):
    fake = NS(model=NS(transcribe=lambda *a, **k: (iter(segments), NS(language=lang))))
    return Transcriber._transcribe(fake, None, None)


def test_drops_silence_and_known_inventions():
    assert run(NS(text=" Thank you.", no_speech_prob=0.1)) == ("", "en")
    assert run(NS(text=" What is the weather?", no_speech_prob=0.9)) == ("", "en")


def test_keeps_real_speech_including_hindi():
    assert run(NS(text=" Thank you, what time is it?", no_speech_prob=0.1))[0] == \
        "Thank you, what time is it?"
    assert run(NS(text=" दिल्ली में तापमान कितना है?", no_speech_prob=0.2), lang="hi") == \
        ("दिल्ली में तापमान कितना है?", "hi")
