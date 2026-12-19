from voice_daemon.daemon import KILL, STAND_DOWN, WAKE_ECHO


def test_kill_phrase():
    assert KILL.search("Shut down, Alfred.")
    assert KILL.search("shutdown alfred")
    assert not KILL.search("Shut the door, Alfred.")


def test_stand_down_phrase():
    assert STAND_DOWN.search("Stand down, Alfred.")
    assert not STAND_DOWN.search("Stand up, Alfred.")


def test_wake_echo_stripped():
    assert WAKE_ECHO.sub("", "Hey Jarvis.") == ""
    assert WAKE_ECHO.sub("", "Hey, Jarvis, stand down, Alfred.") == "stand down, Alfred."
    assert WAKE_ECHO.sub("", "What does Jarvis mean?") == "What does Jarvis mean?"


def test_plain_stand_down_only_as_whole_utterance():
    assert STAND_DOWN.search("Stand down.")
    assert STAND_DOWN.search("down, Alfred.")  # "stand" clipped off at the start
    assert not STAND_DOWN.search("Explain the stand down procedure for a crane.")


def test_custom_wake_phrase_echo_stripped():
    assert WAKE_ECHO.sub("", "Alfred, wake up.") == ""
    assert WAKE_ECHO.sub("", "Alfred wake up, what's the time?") == "what's the time?"
    assert WAKE_ECHO.sub("", "Wake up, Alfred. What's the time?") == "What's the time?"


def test_both_word_orders():
    assert STAND_DOWN.search("Alfred, stand down.")
    assert KILL.search("Alfred shut down")
    assert not KILL.search("Alfred, should I shut the window down?")
