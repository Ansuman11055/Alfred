import re

from voice_daemon.lines import LINES, say


def test_every_line_formats_and_none_repeats_back_to_back():
    fields = {"task": "the report", "result": "Saved.", "text": "call mum", "percent": 15}
    for name, options in LINES.items():
        assert len(options) >= 2 or name in ("lecture_on",), name
        for o in options:
            o.format(**fields)  # no unknown {placeholders}
            assert not re.search(r"[*#`]", o), o  # spoken: no markdown
        seen = [say(name, **fields) for _ in range(20)]
        assert all(a != b for a, b in zip(seen, seen[1:])), name
