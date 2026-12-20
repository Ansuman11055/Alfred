from voice_daemon.tts import COMMA_S, parts


def test_a_breath_at_each_comma_but_none_around_sir():
    assert parts("Sir, I think you should, perhaps, rest.") == [
        ("Sir, I think you should,", COMMA_S), ("perhaps,", COMMA_S), ("rest.", 0.0)]
    assert parts("Done, sir.") == [("Done, sir.", 0.0)]
    assert parts("Very well, sir, opening it now.") == [("Very well, sir, opening it now.", 0.0)]
    assert parts("Done.") == [("Done.", 0.0)]
    assert parts("1,000 kilonewtons.") == [("1,000 kilonewtons.", 0.0)]  # no space: not a pause
