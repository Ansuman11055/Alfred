from core.tools import calendar_add


def test_needs_title_and_valid_time(monkeypatch):
    monkeypatch.setattr(calendar_add, "add_event", lambda *a, **k: "link")
    assert not calendar_add.CalendarAddTool().execute(title="").success
    assert not calendar_add.CalendarAddTool().execute(title="x", at="whenever").success
    r = calendar_add.CalendarAddTool().execute(title="Site visit", at="2030-01-05 09:00")
    assert r.success and "Site visit" in r.content
