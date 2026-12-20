import importlib.util
import tomllib
from pathlib import Path

from shared.vault import use_address

ROOT = Path(__file__).resolve().parents[1]


def load_setup():
    spec = importlib.util.spec_from_file_location("setup_alfred", ROOT / "scripts" / "setup_alfred.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_setup_rewrites_only_its_own_tables(tmp_path, monkeypatch):
    s = load_setup()
    monkeypatch.setattr(s, "VAULT", tmp_path)
    (tmp_path / "alfred.toml").write_text((ROOT / "core" / "config" / "alfred.toml").read_text(encoding="utf-8"),
                                          encoding="utf-8")
    s.set_block("user", f"name = {s.q('Sam')}\naddress = {s.q('ma\'am')}")
    s.set_block("brief", f"feeds = [\n{s.feed('world')}\n{s.feed('formula 1')}\n]\nper_feed = 3")
    cfg = tomllib.loads((tmp_path / "alfred.toml").read_text(encoding="utf-8"))
    assert cfg["user"] == {"name": "Sam", "address": "ma'am"}
    assert [f["label"] for f in cfg["brief"]["feeds"]] == ["World", "Formula 1"]
    assert "formula+1" in cfg["brief"]["feeds"][1]["url"]
    assert cfg["location"]["timezone"] and cfg["voice"]["words"] == []  # untouched tables survive


def test_address_word_replaces_sir():
    assert use_address("Done, sir. Sir, may I open it?", "ma'am") == "Done, ma'am. Ma'am, may I open it?"
    assert use_address("Done, sir.", "sir") == "Done, sir."
    assert use_address("A desire to sire", "boss") == "A desire to sire"
