from core.tools import save_pdf


def test_markdown_becomes_html():
    h = save_pdf.to_html("Shear <notes>", "# Why\nMinimum **shear** steel:\n- stops brittle failure\n- holds bars\n\nDone.")
    assert "<h1>Shear &lt;notes&gt;</h1>" in h and "<h2>Why</h2>" in h
    assert "<b>shear</b>" in h and h.count("<li>") == 2 and "</ul><p>Done.</p>" in h


def test_real_pdf(tmp_path, monkeypatch):
    monkeypatch.setattr(save_pdf, "FOLDER", tmp_path)
    r = save_pdf.SavePdfTool().execute(title="Test: notes?", text="Hello")
    assert r.success and (tmp_path / "Test_ notes.pdf").exists()
    save_pdf.SavePdfTool().execute(title="Test: notes?", text="Again")
    assert (tmp_path / "Test_ notes (2).pdf").exists()  # never overwrites
