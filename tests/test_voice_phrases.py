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


def test_close_it_closes_an_open_hologram_only():
    from voice_daemon import daemon as D
    assert D.HOLO_CLOSE.search("Close it.") and D.HOLO_CLOSE.search("Alfred, close the hologram")
    assert not D.HOLO_CLOSE.search("close the chrome tabs and open my mail and then the weather please")


def test_stand_by_and_go_to_sleep_count_as_stand_down():
    from voice_daemon import daemon as D
    for said in ("Stand by.", "Standby.", "Stand by Alfred", "Alfred, standby", "Stand down, Alfred",
                 "Down, Alfred.", "Go to sleep.", "Alfred, go to standby"):
        assert D.STAND_DOWN.search(said), said
    for said in ("Stand by me is a good song, play it", "Can you go to sleep mode settings in Windows and change it"):
        assert not D.STAND_DOWN.search(said), said


def test_focus_and_quiet_phrases():
    from voice_daemon import daemon as D
    assert D.FOCUS_ON.search("Focus mode") and D.FOCUS_ON.search("Alfred, do not disturb me")
    assert D.QUIET_ON.search("quiet mode please") and D.QUIET_ON.search("Silent mode.")
    assert not D.FOCUS_ON.search("can you explain how to focus on the design part of the essay")
