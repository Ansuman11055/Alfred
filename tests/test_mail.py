import base64

from core.tools import mail


def b64(s):
    return base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")


def test_body_prefers_plain_text_and_skips_attachments():
    payload = {"mimeType": "multipart/mixed", "parts": [
        {"mimeType": "text/plain", "filename": "evil.txt", "body": {"data": b64("attachment text")}},
        {"mimeType": "multipart/alternative", "parts": [
            {"mimeType": "text/html", "body": {"data": b64("<p>Hello <b>html</b></p>")}},
            {"mimeType": "text/plain", "body": {"data": b64("Hello plain")}}]}]}
    assert mail.body_text(payload) == "Hello plain"


def test_html_only_is_made_readable():
    assert "Hello html" in mail.body_text({"mimeType": "text/html", "body": {"data": b64("<p>Hello html</p>")}})


def test_not_connected(monkeypatch):
    monkeypatch.setattr(mail, "_creds", lambda: None)
    assert mail.unread_count() is None
    r = mail.MailUnreadTool().execute()
    assert not r.success and "isn't connected" in r.content
