import httpx
import pytest

from core.tools import download_document as dl


def test_names_and_types():
    assert dl.choose_name("https://example.org/x/User%20Guide.pdf", "application/pdf", None) == "User Guide.pdf"
    assert dl.choose_name("https://x.org/get?id=7", "application/pdf", "ISO 9001: 2015") == "ISO 9001_ 2015.pdf"
    with pytest.raises(dl.Refused, match="not a document type"):
        dl.choose_name("https://x.org/setup.exe", "application/x-msdownload", None)
    with pytest.raises(dl.Refused, match="server says"):
        dl.choose_name("https://x.org/code.pdf", "text/html", None)  # an HTML page posing as a PDF


def serve(monkeypatch, body: bytes, ctype="application/pdf"):
    """Answer every download with body, as a server sending ctype would."""
    client = httpx.Client(transport=httpx.MockTransport(
        lambda req: httpx.Response(200, content=body, headers={"content-type": ctype})))
    monkeypatch.setattr(dl.httpx, "stream", lambda method, url, **kw: client.stream(method, url))
    monkeypatch.setattr(dl, "check_ssrf", lambda url: None)


def test_saves_without_overwriting_and_checks_content(tmp_path, monkeypatch):
    serve(monkeypatch, b"%PDF-1.7 hello")
    first = dl.fetch("https://example.org/Guide.pdf", None, tmp_path)
    second = dl.fetch("https://example.org/Guide.pdf", None, tmp_path)
    assert first.name == "Guide.pdf" and second.name == "Guide (2).pdf"
    serve(monkeypatch, b"MZ\x90 not a pdf")
    with pytest.raises(dl.Refused, match="not really"):
        dl.fetch("https://example.org/fake.pdf", None, tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Guide (2).pdf", "Guide.pdf"]  # no leftovers
