from datetime import timedelta

from core.security.audit import AuditLog
from shared import reminders
from voice_daemon import away


def test_summary_counts_what_really_happened(tmp_path, monkeypatch):
    monkeypatch.setattr(reminders, "vault_dir", lambda: tmp_path)
    audit = AuditLog(tmp_path / "audit.db")
    start = reminders.datetime.now(reminders.TZ) - timedelta(hours=1)
    assert away.summary(start, audit, lambda s: None) == ""  # nothing happened: say nothing
    rid = reminders.add(start + timedelta(minutes=10), "check the slab")
    reminders.finish(rid)
    for decided_by, decision in (("policy", "allowed"), ("policy", "allowed"), ("timeout_deny", "rejected")):
        audit.write(trust_level="L1", agent_name="X", tool_name="t", target="x",
                    decision=decision, decided_by=decided_by)
    assert away.summary(start, audit, lambda s: None) == ("While you were away, sir: one reminder came due, I completed "
                                          "two tasks, and one request timed out without your answer, "
                                          "so I didn't go ahead.")


def test_new_mail_is_mentioned(tmp_path, monkeypatch):
    from datetime import UTC, datetime

    from core.security.audit import AuditLog
    monkeypatch.setattr(away.reminders, "fired_between", lambda a, b: 0)
    text = away.summary(datetime.now(UTC), AuditLog(tmp_path / "a.db"), lambda s: 3)
    assert text == "While you were away, sir: three new emails arrived."
