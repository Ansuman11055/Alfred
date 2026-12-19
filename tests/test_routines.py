from openjarvis.core.types import ToolResult

from core.tools import routines as R


class FakeGateway:
    def __init__(self, deny=()):
        self.calls, self.deny = [], set(deny)

    def execute(self, call, inner):
        self.calls.append(call.name)
        if call.name in self.deny:
            return ToolResult(tool_name=call.name, success=False, content="Permission denied")
        return ToolResult(tool_name=call.name, content="done")


def setup(tmp_path, monkeypatch, toml):
    monkeypatch.setattr(R, "vault_dir", lambda: tmp_path)
    (tmp_path / "routines.toml").write_text(toml, encoding="utf-8")


def test_every_step_goes_through_the_gateway(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, '[m]\nsteps = [{ tool = "list_reminders" }, { say = "Hi" }, '
                                 '{ tool = "list_windows" }, { tool = "no_such_tool" }]')
    gw = FakeGateway(deny={"list_windows"})
    out = R.run("m", gw)
    assert gw.calls == ["list_reminders", "list_windows"]
    assert "2. say: Hi" in out and "3. list_windows: FAILED" in out and "4. no_such_tool: not a tool" in out


def test_stop_on_fail_and_no_nesting(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, '[m]\nsteps = [{ tool = "list_windows", stop_on_fail = true }, '
                                 '{ tool = "list_reminders" }]\n[loop]\nsteps = [{ tool = "run_routine" }]')
    gw = FakeGateway(deny={"list_windows"})
    assert "Stopped here" in R.run("m", gw) and gw.calls == ["list_windows"]
    assert "not a tool" in R.run("loop", FakeGateway())  # a routine cannot start routines
    assert R.run("nope", gw).startswith("No routine called 'nope'")


def test_default_routines_are_valid_and_use_real_tools(tmp_path, monkeypatch):
    import core.tools  # noqa: F401  (registers every tool)
    monkeypatch.setattr(R, "vault_dir", lambda: tmp_path)
    for name, routine in R.routines().items():
        for step in routine["steps"]:
            assert "say" in step or R.ToolRegistry.contains(step["tool"]), (name, step)
