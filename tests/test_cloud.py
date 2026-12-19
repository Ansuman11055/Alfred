import httpx
import pytest

from core.tools import cloud


def test_skips_missing_keys_and_falls_through(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setenv("OPENROUTER_API_KEY", "o")
    called = []

    def post(url, **kw):
        called.append(url)
        req = httpx.Request("POST", url)
        if "groq" in url:
            return httpx.Response(429, request=req)  # rate-limited: try the next one
        return httpx.Response(200, request=req, json={"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setattr(cloud.httpx, "post", post)
    assert cloud.ask("q") == ("OpenRouter", "ok")
    assert len(called) == 2 and "groq" in called[0]


def test_no_keys_is_a_clear_error(monkeypatch):
    for _, env, _, _ in cloud.PROVIDERS:
        monkeypatch.delenv(env, raising=False)
    with pytest.raises(RuntimeError, match="no keys set"):
        cloud.ask("q")
