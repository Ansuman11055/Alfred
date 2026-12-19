import httpx
import pytest

from core.tools import download_document as dl


def test_names_and_types():
    assert dl.choose_name("https://bis.gov.in/x/IS%20456.pdf", "application/pdf", None) == "IS 456.pdf"
    assert dl.choose_name("https://x.org/get?id=7", "application/pdf", "IS 800: 2007") == "IS 800_ 2007.pdf"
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
    first = dl.fetch("https://example.org/IS456.pdf", None, tmp_path)
    second = dl.fetch("https://example.org/IS456.pdf", None, tmp_path)
    assert first.name == "IS456.pdf" and second.name == "IS456 (2).pdf"
    serve(monkeypatch, b"MZ\x90 not a pdf")
    with pytest.raises(dl.Refused, match="not really"):
        dl.fetch("https://example.org/fake.pdf", None, tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["IS456 (2).pdf", "IS456.pdf"]  # no leftovers
