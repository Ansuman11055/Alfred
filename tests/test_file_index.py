import docx

from shared import file_index as F

DENY = {"globs": ["**/.env*", "**/*.key"], "dirs": [], "write_protected": []}


def build(tmp_path, monkeypatch):
    vault, docs = tmp_path / "vault", tmp_path / "Documents"
    vault.mkdir()
    (docs / "site" / "node_modules").mkdir(parents=True)
    monkeypatch.setattr(F, "vault_dir", lambda: vault)
    (docs / "site" / "soil_report.txt").write_text(
        "Garden survey: the bearing capacity of the old shed floor (SBC) 180 kg at the back wall.", encoding="utf-8")
    d = docx.Document()
    d.add_paragraph("Minutes: launch date agreed for 15 March.")
    d.save(docs / "meeting.docx")
    (docs / "plan.md").write_text("Trip plan: a long footpath walk by the lake.", encoding="utf-8")
    (docs / "site" / "node_modules" / "skip.txt").write_text("bearing", encoding="utf-8")
    (docs / ".env").write_text("SECRET bearing", encoding="utf-8")
    (docs / "api.key").write_text("bearing", encoding="utf-8")
    return {"folders": [str(docs)], "skip": ["node_modules"]}, docs


def test_finds_by_content_and_skips_secrets(tmp_path, monkeypatch):
    cfg, docs = build(tmp_path, monkeypatch)
    assert F.scan(cfg, DENY) == {"read": 3, "dropped": 0, "files": 3}
    hits = F.search("bearing capacity")
    assert [h["path"] for h in hits] == [str(docs / "site" / "soil_report.txt")]
    assert "[bearing]" in hits[0]["snippet"]
    assert F.search("launch date", kind="word")[0]["path"].endswith("meeting.docx")
    assert F.search("footpath walk")[0]["kind"] == "text"
    assert F.search("SECRET") == []
    assert F.indexed(str(docs / "SITE" / "Soil_Report.txt"))  # Windows paths ignore case
    assert not F.indexed(str(docs / ".env"))


def test_rescan_reads_only_changes_and_drops_deleted(tmp_path, monkeypatch):
    cfg, docs = build(tmp_path, monkeypatch)
    F.scan(cfg, DENY)
    assert F.scan(cfg, DENY)["read"] == 0
    (docs / "meeting.docx").unlink()
    (docs / "site" / "soil_report.txt").write_text("SBC revised to 200 kg", encoding="utf-8")
    assert F.scan(cfg, DENY) == {"read": 1, "dropped": 1, "files": 2}
    assert F.search("launch") == []
    assert "200" in F.excerpt(F.indexed(str(docs / "site" / "soil_report.txt")), "SBC")


def test_excerpt_merges_passages_and_caps_length(tmp_path, monkeypatch):
    cfg, docs = build(tmp_path, monkeypatch)
    (docs / "long.txt").write_text(("filler " * 300 + "SBC 150. ") * 40, encoding="utf-8")
    F.scan(cfg, DENY)
    text = F.excerpt(F.indexed(str(docs / "long.txt")), "SBC")
    assert "SBC 150" in text and len(text) <= 6000 + 40 * 3
