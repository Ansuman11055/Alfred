import pytest

from cad.staad.schedule import (
    ast_required,
    bar_schedule,
    cut_length,
    kg,
    moments,
    mu_lim,
    pick_bars,
    schedules,
)


def test_annex_g_matches_sp16():
    # SP 16 Table 2: M20, Fe415, Mu/bd2 = 2.15 -> pt 0.696 %, i.e. 720 mm2 for 230 x 450
    assert ast_required(100, 230, 450, 20, 415) == pytest.approx(720, abs=2)
    assert mu_lim(230, 450, 20, 415) == pytest.approx(128.5, abs=0.1)
    assert ast_required(130, 230, 450, 20, 415) is None  # over the limit: not drafted


def test_minimum_steel_governs_small_moments():
    assert ast_required(5, 300, 409) == pytest.approx(0.85 * 300 * 409 / 500)


def test_bar_choice_least_steel_that_fits_one_layer():
    assert pick_bars(719.6, 300) == (4, 16)  # 804 mm2 beats 3T20 (942) and 2T25 (982)
    assert pick_bars(1900, 230) is None  # 4T25 is 1963 mm2 but won't fit in 230 wide


def test_cut_length_and_weight():
    assert cut_length(5000, 16) == 5206  # 5000 - 50 + 320 - 64
    assert kg(4, 16, 5206) == pytest.approx(32.9, abs=0.05)


def test_sagging_and_hogging_found_by_position_not_sign():
    r = {"length_m": 5.0, "moment_knm": [-48.67, 93.92], "moment_at_m": [2.5, 5.0]}
    assert moments(r) == (48.67, 93.92)
    flipped = {**r, "moment_knm": [-93.92, 48.67], "moment_at_m": [0.0, 2.5]}
    assert moments(flipped) == (48.67, 93.92)


def test_schedules_mark_by_floor_and_bbs_skips_what_it_cant_draft():
    nodes = {1: (0, 0, 0), 2: (5, 0, 0), 3: (0, 3, 0), 4: (5, 3, 0)}
    base = {"axial_kn": [0, 200], "shear_kn": [-80, 80], "moment_at_m": [2.5, 0.0]}
    members = [
        {"member": 1, "kind": "column", "nodes": [1, 3], "length_m": 3, "b_mm": 300, "d_mm": 450, **base, "moment_knm": [-20, 30]},
        {"member": 2, "kind": "column", "nodes": [2, 4], "length_m": 3, "b_mm": 300, "d_mm": 450, **base, "moment_knm": [-20, 30]},
        {"member": 3, "kind": "beam", "nodes": [3, 4], "length_m": 5, "b_mm": 300, "d_mm": 450, **base, "moment_knm": [-60, 400]}]
    brows, crows = schedules(members, nodes)
    assert [b["mark"] for b in brows] == ["B1"] and [c["mark"] for c in crows] == ["C1", "C2"]
    assert (brows[0]["sag"], brows[0]["hog"], brows[0]["floor"]) == (60, 400, 1)
    rows, skipped = bar_schedule(brows)
    assert [r["bar"] for r in rows] == ["B1-B"] and skipped == ["B1 top: Mu over the singly reinforced limit"]
    assert rows[0]["ast_prov"] >= rows[0]["ast_req"]
