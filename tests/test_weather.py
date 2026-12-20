from core.tools.weather import pick

PERTH_UK = {"name": "Perth", "admin1": "Scotland", "country": "United Kingdom"}
PERTH_AU = {"name": "Perth", "admin1": "Western Australia", "admin2": "Perth", "country": "Australia"}


def test_pick_uses_region_hints():
    assert pick([PERTH_UK, PERTH_AU], ["Western Australia"]) is PERTH_AU
    assert pick([PERTH_UK, PERTH_AU], ["australia"]) is PERTH_AU


def test_pick_falls_back_to_top_result_and_handles_none():
    assert pick([PERTH_UK, PERTH_AU], []) is PERTH_UK
    assert pick([PERTH_UK], ["Atlantis"]) is PERTH_UK
    assert pick([], []) is None
