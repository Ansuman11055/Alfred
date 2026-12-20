from voice_daemon.quick import SHIFT, youtube_keys

L, J = 0x4C, 0x4A


def test_playback_commands_map_to_youtube_shortcuts():
    assert youtube_keys("skip 30 seconds") == [L] * 3
    assert youtube_keys("Alfred, go back 10 seconds") == [J]
    assert youtube_keys("rewind 2 minutes") == [J] * 12
    assert youtube_keys("skip ahead") == [L]
    assert youtube_keys("speed it up") == [(SHIFT, 0xBE)]
    assert youtube_keys("slow down") == [(SHIFT, 0xBC)]
    assert youtube_keys("mute") == [0x4D]
    assert youtube_keys("full screen") == [0x46]
    assert youtube_keys("turn on captions") == [0x43]
    assert youtube_keys("restart the video") == [0x30]
    assert youtube_keys("jump to the middle") == [0x35]


def test_rewind_phrasings():
    assert youtube_keys("Skip back 10 seconds.") == [J]  # was read as a skip ahead
    assert youtube_keys("Rewind ten seconds") == [J]
    assert youtube_keys("go back 20s") == [J] * 2
    assert youtube_keys("Go back.") == [J]
    assert youtube_keys("rewind a bit") == [J]
    assert youtube_keys("forward thirty seconds") == [L] * 3


def test_everyday_requests_are_left_to_the_brain():
    for text in ("restart my computer", "make Word full screen", "can you make my laptop faster",
                 "mute my microphone", "skip", "next song", "what's the speed of light",
                 "go back to the previous folder and open the report from yesterday please"):
        assert youtube_keys(text) is None, text
