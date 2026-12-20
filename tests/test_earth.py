from core.tools import earth
from voice_daemon import daemon as D


def test_quake_summary_reads_well():
    assert earth.quake_summary([], "Perth", 30, 500).startswith("No earthquakes")
    qs = [{"mag": 5.1, "place": "72 km NNW of Thang, India", "when": "30 Nov"}, {"mag": 3.0}]
    s = earth.quake_summary(qs, "Perth", 30, 500)
    assert "2 earthquakes" in s and "magnitude 5.1" in s and "30 Nov" in s


def test_show_view_zoom_and_close_write_the_hud_state(tmp_path, monkeypatch):
    monkeypatch.setattr(earth, "STATE", tmp_path / "earth.json")
    t = earth.EarthTool()
    t.execute(action="show")
    assert earth.read()["open"] and earth.read()["view"] == "globe"
    t.execute(action="satellite")
    t.execute(action="zoom_in")
    s = earth.read()
    assert s["view"] == "satellite" and s["zoom"] > 1
    s["quakes"] = [{"mag": 4}]
    earth.write(s)
    t.execute(action="close")
    assert not earth.read()["open"] and "quakes" not in earth.read()


def test_voice_commands_only_while_open():
    assert D.earth_command("close it") == "close" and D.earth_command("zoom in") == "zoom_in"
    assert D.earth_command("zoom out a bit") == "zoom_out" and D.earth_command("what's the weather") is None


def test_show_the_earth_is_a_fixed_command_and_views_switch_while_open():
    for said in ("show me the earth", "Alfred, open the globe", "bring up the earth view"):
        assert D.EARTH_SHOW.search(said), said
    for said in ("show me the earth's population", "open chrome", "what is the earth's radius"):
        assert not D.EARTH_SHOW.search(said), said
    assert D.earth_command("satellite view") == "satellite" and D.earth_command("globe view") == "globe"


def test_starts_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "vault_dir", lambda: tmp_path)
    (tmp_path / "hud").mkdir()
    (tmp_path / "hud" / "earth.json").write_text('{"open": true, "view": "satellite"}', encoding="utf-8")
    D.earth_reset()
    assert '"open": false' in (tmp_path / "hud" / "earth.json").read_text(encoding="utf-8")
