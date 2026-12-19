import contextlib
import json

from core import agent


class FakeResponse:
    def __init__(self, lines):
        self._lines = [json.dumps(x) for x in lines]

    def raise_for_status(self):
        pass

    def iter_lines(self):
        yield from self._lines


def test_stream_chat_forwards_text_and_parses_tool_calls(monkeypatch):
    lines = [{"message": {"content": "Let me "}}, {"message": {"content": "check."}},
             {"message": {"content": "", "tool_calls": [
                 {"function": {"name": "web_search", "arguments": {"query": "Mandi weather"}}}]}},
             {"done": True, "prompt_eval_count": 100, "eval_count": 7}]
    monkeypatch.setattr(agent.httpx, "stream",
                        lambda *a, **k: contextlib.nullcontext(FakeResponse(lines)))
    got = []
    out = agent.stream_chat({"model": "m"}, got.append)
    assert got == ["Let me ", "check."]
    assert out["content"] == "Let me check."
    assert out["tool_calls"] == [{"id": "call_0", "name": "web_search",
                                  "arguments": '{"query": "Mandi weather"}'}]
    assert out["usage"]["total_tokens"] == 107


def test_memory_waits_for_a_quiet_spell(monkeypatch):
    import time

    from core import streaming
    got = []
    monkeypatch.setattr(streaming.routes, "_record_completed_exchange",
                        lambda ms, q, c, **kw: got.append(q))
    monkeypatch.setattr(streaming, "MEMORY_IDLE_SEC", 0.2)
    streaming.remember_later(None, "first", "a", None)
    time.sleep(0.1)
    streaming.remember_later(None, "second", "b", None)  # pushes the flush back
    time.sleep(0.15)
    assert got == []
    time.sleep(0.2)
    assert got == ["first", "second"]
