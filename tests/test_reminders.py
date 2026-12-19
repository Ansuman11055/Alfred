from datetime import datetime

import pytest

from shared import reminders as R

NOW = datetime(2026, 12, 18, 17, 0, tzinfo=R.TZ)


@pytest.mark.parametrize(("kw", "expect"), [
    ({"minutes": 20}, "2026-12-18 17:20"),
    ({"at": "18:30"}, "2026-12-18 18:30"),
    ({"at": "6 pm"}, "2026-12-18 18:00"),
    ({"at": "6:15 am"}, "2026-12-19 06:15"),  # already past today: tomorrow
    ({"at": "12 am"}, "2026-12-19 00:00"),
    ({"at": "2026-12-25 09:00"}, "2026-12-25 09:00"),
])
def test_parse_when(kw, expect):
    assert f"{R.parse_when(now=NOW, **kw):%Y-%m-%d %H:%M}" == expect


@pytest.mark.parametrize("bad", [{"at": "teatime"}, {"at": "25:00"}, {"minutes": -5}, {}])
def test_bad_times_are_refused(bad):
    with pytest.raises(ValueError):
        R.parse_when(now=NOW, **bad)


def test_store_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "vault_dir", lambda: tmp_path)
    rid = R.add(NOW, "check the slab")
    assert R.due_now(NOW) == [(rid, NOW, "check the slab")]
    assert R.finish(rid) and not R.finish(rid)  # spoken once only
    assert R.due_now(NOW) == []
