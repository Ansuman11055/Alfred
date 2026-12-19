from core.tools.weather import pick

MANDI_SS = {"name": "Mandi", "admin1": "Western Equatoria", "country": "South Sudan"}
MANDI_HP = {"name": "Mandi", "admin1": "Himachal Pradesh", "admin2": "Mandi", "country": "India"}


def test_pick_uses_region_hints():
    assert pick([MANDI_SS, MANDI_HP], ["Himachal Pradesh"]) is MANDI_HP
    assert pick([MANDI_SS, MANDI_HP], ["india"]) is MANDI_HP


def test_pick_falls_back_to_top_result_and_handles_none():
    assert pick([MANDI_SS, MANDI_HP], []) is MANDI_SS
    assert pick([MANDI_SS], ["Atlantis"]) is MANDI_SS
    assert pick([], []) is None
