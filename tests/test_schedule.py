from datetime import datetime

from voice_daemon import schedule

ROUTINES = {"good_morning": {"at": "07:30", "days": ["mon", "tue", "wed", "thu", "fri"]},
            "wrap_up": {"at": "21:00"}, "work_mode": {}}
FRI_0731 = datetime(2026, 12, 18, 7, 31)  # a Friday


def test_due_at_its_time_on_its_days_once():
    ran = set()
    assert schedule.due(ROUTINES, FRI_0731, ran) == ["good_morning"]
    ran.add(("good_morning", "2026-12-18"))
    assert schedule.due(ROUTINES, FRI_0731, ran) == []  # once a day
    assert schedule.due(ROUTINES, datetime(2026, 12, 19, 7, 31), set()) == []  # Saturday: not a listed day
    assert schedule.due(ROUTINES, datetime(2026, 12, 18, 7, 40), set()) == []  # missed the window
    assert schedule.due(ROUTINES, datetime(2026, 12, 19, 21, 1), set()) == ["wrap_up"]  # no days = every day
