import pytest

from core.tools.system import target
from voice_daemon.schedule import battery_due


@pytest.mark.parametrize(("raw", "now", "new"), [
    ("up", 95, 100), ("down", 5, 0), ("louder", 30, 40), ("40%", 0, 40), (140, 0, 100), ("-3", 50, 0)])
def test_levels(raw, now, new):
    assert target(raw, now) == new


def test_bad_level_is_refused():
    with pytest.raises(ValueError):
        target("loud-ish", 50)


def test_battery_warns_once_per_level_and_resets_on_charge():
    warned: set[int] = set()
    assert battery_due(40, False, warned) is None
    assert battery_due(15, False, warned) == 15
    assert battery_due(14, False, warned) is None  # already said
    assert battery_due(7, False, warned) == 7
    assert battery_due(6, True, warned) is None and not warned  # plugged in: reset
    assert battery_due(5, False, warned) == 7  # crossed both while away: one line, the lower
    assert battery_due(5, False, warned) is None
