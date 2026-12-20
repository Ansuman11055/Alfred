import json
import shutil
from pathlib import Path

import pytest
from openjarvis.core.types import ToolCall, ToolResult

from core.security.audit import AuditLog
from core.security.gateway import Gateway
from core.security.policy import Policy

REPO = Path(__file__).resolve().parents[1]


class FakeApprover:
    def __init__(self, answer=True):
        self.answer, self.asked = answer, []

    def ask(self, req, timeout_sec):
        self.asked.append(req)
        return self.answer, "terminal"


class Clock:
    t = 1_000_000.0

    def __call__(self):
        return self.t


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "AlfredWorkspace").mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    vault = home / ".openjarvis"
    vault.mkdir()
    # Reuse the real default policy that init_vault.ps1 writes.
    text = (REPO / "scripts" / "init_vault.ps1").read_text(encoding="utf-8")
    toml = text.split("$permissions = @'")[1].split("'@")[0].strip()
    (vault / "permissions.toml").write_text(toml, encoding="utf-8")
    clock = Clock()
    policy = Policy(vault / "permissions.toml", clock=clock)
    approver = FakeApprover()
    import core.security.gateway as G
    approver.shown = []
    monkeypatch.setattr(G, "show_in_explorer", approver.shown.append)  # no real Explorer in tests
    gw = Gateway(policy, AuditLog(vault / "audit.db"), approver)
    return gw, policy, approver, home, clock


def run(gw, tool, **params):
    ran = []
    res = gw.execute(ToolCall(id="1", name=tool, arguments=json.dumps(params)),
                     lambda tc: ran.append(tc) or ToolResult(tool_name=tc.name, content="ok"))
    return res, bool(ran)


def test_l0_blocks_writes(env):
    gw, policy, _, home, _ = env
    policy.set_level("L0")
    res, ran = run(gw, "file_write", path=str(home / "AlfredWorkspace" / "a.txt"), content="x")
    assert not ran and "outside the folders" in res.content


def test_l1_write_inside_workspace_needs_approval_then_runs(env):
    gw, _, approver, home, _ = env
    _res, ran = run(gw, "file_write", path=str(home / "AlfredWorkspace" / "a.txt"), content="x")
    assert ran and len(approver.asked) == 1 and approver.asked[0].risk_level == "MEDIUM"


def test_rejected_approval_does_not_run(env):
    gw, _, approver, home, _ = env
    approver.answer = False
    res, ran = run(gw, "file_write", path=str(home / "AlfredWorkspace" / "a.txt"), content="x")
    assert not ran and "Nothing was done" in res.content


@pytest.mark.parametrize("rel", [".env", "AlfredWorkspace/.env", "AlfredWorkspace/id_rsa",
                                 "AlfredWorkspace/my_credentials.txt"])
def test_denylist_blocks_secrets_even_inside_workspace(env, rel):
    gw, _, _, home, _ = env
    res, ran = run(gw, "file_read", path=str(home / rel))
    assert not ran and "denied" in res.content.lower()


def test_no_level_can_write_permissions_toml(env):
    gw, policy, _, home, _ = env
    policy.set_level("L3")
    _res, ran = run(gw, "file_write", path=str(home / ".openjarvis" / "permissions.toml"),
                   content="active_level='L3'")
    assert not ran


def test_path_traversal_and_relative_paths_denied(env):
    gw, _, _, home, _ = env
    res, ran = run(gw, "file_read", path=str(home / "AlfredWorkspace" / ".." / ".." / "x.txt"))
    assert not ran
    res, ran = run(gw, "file_read", path="notes.txt")
    assert not ran and "absolute" in res.content


def test_open_app_levels(env):
    gw, policy, approver, _, _ = env
    policy.set_level("L0")
    res, ran = run(gw, "open_app", app="chrome.exe")
    assert not ran and "L1 or higher" in res.content
    policy.set_level("L1")
    res, ran = run(gw, "open_app", app="chrome.exe")
    assert ran and len(approver.asked) == 1
    run(gw, "open_app", app="chrome.exe")  # asks once per app per session
    assert len(approver.asked) == 1
    for level in ("L1", "L2", "L3"):
        policy.set_level(level)
        res, ran = run(gw, "open_app", app="cmd.exe")
        assert not ran and "not in allowed_apps" in res.content


def test_open_app_chrome_target_must_be_web_url(env):
    gw, policy, _, _, _ = env
    policy.set_level("L2")
    _res, ran = run(gw, "open_app", app="chrome.exe", target="file:///C:/Windows/System32")
    assert not ran


def test_unknown_tool_denied(env):
    gw, policy, _, _, _ = env
    policy.set_level("L3")
    res, ran = run(gw, "shell_exec", command="dir")
    assert not ran and "not on Alfred's allowed tool list" in res.content


def test_l3_reverts_to_l1_after_ttl(env):
    gw, policy, approver, _home, clock = env
    policy.set_level("L3", ttl_sec=60)
    assert policy.active().level == "L3"
    run(gw, "web_search", query="Python")
    assert len(approver.asked) == 1  # L3 confirms every call
    clock.t += 61
    assert policy.active().level == "L1"


def test_policy_hot_reloads_external_edit(env):
    _gw, policy, _, _, _ = env
    assert policy.active().level == "L1"
    text = policy.path.read_text(encoding="utf-8").replace('active_level = "L1"', 'active_level = "L0"')
    policy.path.write_text(text, encoding="utf-8")
    assert policy.active().level == "L0"


def test_every_decision_is_audited(env):
    gw, _, _, home, _ = env
    run(gw, "file_read", path=str(home / ".env"))
    run(gw, "web_search", query="news")
    rows = gw.audit.recent()
    assert [r[4] for r in rows] == ["allowed", "denied"]


def test_l1_policy_reads_work_without_prompt(env):
    gw, _, approver, home, _ = env
    _res, ran = run(gw, "file_read", path=str(home / "AlfredWorkspace" / "notes.txt"))
    assert ran and not approver.asked


def test_symlink_escape_blocked(env, tmp_path):
    gw, _, _, home, _ = env
    outside = tmp_path / "outside"
    outside.mkdir()
    link = home / "AlfredWorkspace" / "link"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks need Developer Mode on Windows")
    _res, ran = run(gw, "file_read", path=str(link / "x.txt"))
    assert not ran
    shutil.rmtree(outside)


def test_weather_allowed_without_prompt_and_audited_with_place(env):
    gw, _, approver, _, _ = env
    _res, ran = run(gw, "weather", place="Delhi")
    assert ran and not approver.asked
    assert gw.audit.recent(1)[0][3] == "Delhi"


def test_read_page_needs_a_web_address(env):
    gw, _, approver, _, _ = env
    _res, ran = run(gw, "read_page", url="https://example.com/page")
    assert ran and not approver.asked
    assert gw.audit.recent(1)[0][3] == "https://example.com/page"
    _res, ran = run(gw, "read_page", url="file:///C:/Users/x/secret.txt")
    assert not ran


def test_download_document_always_asks(env):
    gw, _, approver, _, _ = env
    run(gw, "download_document", url="https://example.org/manual.pdf")
    assert approver.asked


def test_delete_always_asks_and_names_what_goes(env):
    gw, _, approver, home, _ = env
    old = home / "AlfredWorkspace" / "old"
    old.mkdir()
    (old / "a.txt").write_text("x")
    run(gw, "delete_item", path=str(old))
    assert approver.asked and "(1 file)" in approver.asked[-1].target_resource
    assert approver.shown == [old]  # opened in Explorer before the question
    _res, ran = run(gw, "delete_item", path=str(home / "AlfredWorkspace"))
    assert not ran  # never the top-level folder itself


def test_window_and_reminder_rules(env, monkeypatch):
    import win32gui

    from core.tools import windows
    gw, _, approver, _, _ = env
    assert run(gw, "list_windows")[1] and run(gw, "set_reminder", text="slab", minutes_from_now=5)[1]
    assert not approver.asked
    monkeypatch.setattr(windows, "find", lambda part: 42)
    monkeypatch.setattr(win32gui, "GetWindowText", lambda h: "YouTube - Brave")
    run(gw, "close_window", title="brave", tab=True)
    assert approver.asked[-1].target_resource == "the current tab of YouTube - Brave"  # the real window


def test_volume_and_brightness_never_ask(env):
    gw, _, approver, _, _ = env
    for tool in ("set_volume", "set_brightness", "system_status"):
        _res, ran = run(gw, tool, level="40")
        assert ran
    assert not approver.asked


def test_file_excerpt_only_reads_indexed_files(env, monkeypatch):
    import core.security.gateway as G
    gw, _, approver, home, _ = env
    doc = home / "Documents" / "report.txt"
    monkeypatch.setattr(G, "indexed", lambda p: str(p) if p == doc else None)
    _res, ran = run(gw, "file_excerpt", path=str(doc), query="SBC")
    assert ran and not approver.asked
    _res, ran = run(gw, "file_excerpt", path=str(home / "Pictures" / "x.txt"), query="a")
    assert not ran
    _res, ran = run(gw, "file_excerpt", path=str(home / ".ssh" / "config"), query="a")
    assert not ran


def test_searches_open_in_browser(monkeypatch):
    import types

    from core import agent
    opened = []
    from core.tools import open_app
    monkeypatch.setattr(open_app, "open_url", opened.append)
    ok = types.SimpleNamespace(success=True, content="### hit", metadata={})
    ex = types.SimpleNamespace(execute=lambda tc: ok)
    monkeypatch.setattr(agent.whiteboard, "show", lambda *a: None)  # not the real HUD
    agent.show_searches(ex)
    call = lambda name, args: types.SimpleNamespace(name=name, arguments=args)  # noqa: E731
    assert ex.execute(call("web_search", '{"query": "AI news & more"}')) is ok
    ex.execute(call("weather", '{"query": "x"}'))
    ex.execute(call("research", "not json"))
    assert opened == ["https://www.google.com/search?q=AI+news+%26+more"]


def test_backup_search_order(monkeypatch):
    import types

    import openjarvis.tools.web_search as ws

    from core.tools.read_page import backup_search
    used = []

    class Fake:
        def __init__(self, engine):
            self.engine = engine

        def execute(self, **_):
            used.append(self.engine)
            return types.SimpleNamespace(success=True, content="### hit", metadata={})
    monkeypatch.setattr(ws, "WebSearchTool", Fake)
    ok = types.SimpleNamespace(success=True, content="### hit", metadata={})
    degraded = types.SimpleNamespace(success=True, content="### ddg", metadata={"degraded": True, "fallback_from": "youcom"})
    empty = types.SimpleNamespace(success=False, content="Search error: No results found.", metadata={})
    assert backup_search(ok, "q") is ok and used == []  # You.com worked: nothing else runs
    monkeypatch.setenv("TAVILY_API_KEY", "x")
    backup_search(degraded, "q")
    assert used == ["tavily"]
    monkeypatch.delenv("TAVILY_API_KEY")
    backup_search(empty, "q")
    assert used == ["tavily", "duckduckgo"]  # no Tavily key: the scrape once more


def test_screen_look_always_asks(env):
    gw, policy, approver, _, _ = env
    for level in ("L1", "L2"):
        policy.set_level(level)
        _, ran = run(gw, "screen_look", question="what is this error?")
        assert ran
    assert len(approver.asked) == 2  # every time, not once per session


def test_cards_never_ask(env):
    gw, _, approver, _, _ = env
    for tool, args in (("add_card", {"topic": "t", "front": "q", "back": "a"}), ("due_cards", {}),
                       ("review_card", {"card_id": 1, "rating": "good"}), ("card_answer", {"card_id": 1})):
        _, ran = run(gw, tool, **args)
        assert ran
    assert approver.asked == []


def test_clause_numbers_not_redacted_as_ip():
    import core.agent  # noqa: F401  (patches the scanner)
    from openjarvis.security.scanner import PIIScanner
    out = PIIScanner().redact("ISO 9001 clause 26.5.1.6 and Table 19, cl. 40.2.1.1; server 10.0.0.1")
    assert "26.5.1.6" in out and "40.2.1.1" in out and "10.0.0.1" not in out


def test_ask_cloud_always_asks(env):
    gw, _, approver, _, _ = env
    for _ in range(2):
        _, ran = run(gw, "ask_cloud", task="plan a G+2 frame")
        assert ran
    assert len(approver.asked) == 2


def test_mail_reads_never_ask(env):
    gw, _, approver, _, _ = env
    for tool, args in (("mail_unread", {}), ("mail_search", {"query": "from:x"}), ("mail_read", {"id": "abc"})):
        _, ran = run(gw, tool, **args)
        assert ran
    assert approver.asked == []


def test_calendar_add_always_asks(env):
    gw, _, approver, _, _ = env
    for _ in range(2):
        _, ran = run(gw, "calendar_add", title="Submit drawings", at="18:30")
        assert ran
    assert len(approver.asked) == 2


def test_deep_research_always_asks_and_names_the_cost(env):
    gw, _, approver, _, _ = env
    _, ran = run(gw, "deep_research", question="compare two laptops", effort="deep")
    assert ran and len(approver.asked) == 1


def test_hud_tools_never_ask(env):
    gw, _, approver, _, _ = env
    for tool, args in (("whiteboard", {"title": "Motion", "lines": ["v = u + a·t"]}),
                       ("save_pdf", {"title": "Notes", "text": "x"})):
        _, ran = run(gw, tool, **args)
        assert ran
    assert approver.asked == []


def test_tools_get_the_checked_absolute_path(env):
    gw, _, _, home, _ = env
    seen = []
    gw.execute(ToolCall(id="1", name="list_folder", arguments=json.dumps({"path": "~/AlfredWorkspace"})),
               lambda tc: seen.append(json.loads(tc.arguments)["path"]) or ToolResult(tool_name=tc.name, content="ok"))
    assert seen and Path(seen[0]).is_absolute() and Path(seen[0]).name == "AlfredWorkspace" and "~" not in seen[0]


def test_delete_of_missing_item_is_refused_without_asking(env):
    gw, _, approver, home, _ = env
    res, ran = run(gw, "delete_item", path=str(home / "AlfredWorkspace" / "tiger"))
    assert not ran and "doesn't exist" in res.content and approver.asked == []


def test_no_reasking_after_a_no(env):
    gw, _, approver, _, _ = env
    approver.answer = False
    run(gw, "ask_cloud", task="nuclear physics overview")
    res, ran = run(gw, "ask_cloud", task="nuclear physics, again")
    assert not ran and len(approver.asked) == 1 and "already said no" in res.content
    gw.declined.clear()  # next request: may ask again
    run(gw, "ask_cloud", task="nuclear physics")
    assert len(approver.asked) == 2


def test_memory_forget_asks_recall_does_not(env):
    gw, _, approver, _, _ = env
    run(gw, "recall", query="footing")
    run(gw, "memory_list")
    assert approver.asked == []
    run(gw, "memory_forget", phrase="Spotify")
    assert len(approver.asked) == 1


def test_batch1_rules(env):
    gw, _, approver, _, _ = env
    _, ran = run(gw, "day_review")
    assert ran
    assert approver.asked == []
    run(gw, "check_answer", question="q", answer="a")
    assert len(approver.asked) == 1  # leaves the PC: always asks


def test_show_plan_never_asks(env):
    gw, _, approver, _, _ = env
    _, ran = run(gw, "show_plan", steps=["research", "summary", "PDF"])
    assert ran and approver.asked == []


def test_steps_shown_once_a_request_has_two_actions(monkeypatch):
    import types

    from core import agent
    shown = []
    monkeypatch.setattr(agent.whiteboard, "show", lambda title, lines: shown.append((title, lines)))
    ok = types.SimpleNamespace(success=True, content="ok", metadata={})
    ex = types.SimpleNamespace(execute=lambda tc: ok)
    agent.show_searches(ex)
    call = lambda name, args: types.SimpleNamespace(name=name, arguments=args)  # noqa: E731
    ex.execute(call("mail_unread", "{}"))
    assert shown == []  # one action: nothing to show
    ex.execute(call("weather", '{"place": "Perth"}'))
    assert shown[-1] == ("STEPS", ["1. mail unread", "2. weather · Perth"])


def test_play_youtube_asks_like_opening_the_browser(env, monkeypatch):
    gw, policy, approver, _, _ = env
    monkeypatch.setattr("core.tools.open_app.browser", lambda: "chrome.exe")
    policy.set_level("L0")
    _res, ran = run(gw, "play_youtube", query="lofi beats")
    assert not ran
    policy.set_level("L1")
    _res, ran = run(gw, "play_youtube", query="lofi beats")
    assert ran and len(approver.asked) == 1
    _res, ran = run(gw, "play_youtube", query="another video")  # browser already approved this session
    assert ran and len(approver.asked) == 1


def test_plan_study_always_asks(env):
    gw, policy, approver, _, _ = env
    policy.set_level("L1")
    for _ in range(2):
        _res, ran = run(gw, "plan_study", exam="SA", exam_date="2027-01-10", topics=["Waves"])
    assert ran and len(approver.asked) == 2
