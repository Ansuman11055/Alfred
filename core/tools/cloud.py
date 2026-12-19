"""ask_cloud (PRD FR-7b): send one hard task to a free cloud model, only after the user approves it.
Free tiers only, through each provider's OpenAI-compatible endpoint; a provider without a key is
skipped, and the next one is tried when one fails or is rate-limited."""
import os
from typing import Any

import httpx
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

# (name, key env var, endpoint, model). Models checked against each provider's list on 2026-12-19.
PROVIDERS = [
    ("Gemini", "GEMINI_API_KEY",
     "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "gemini-3.5-flash"),
    ("Groq", "GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-120b"),
    ("OpenRouter", "OPENROUTER_API_KEY", "https://openrouter.ai/api/v1/chat/completions",
     "google/gemma-4-31b-it:free"),
]
MAX_TASK = 60_000  # characters sent; a long document is cut, not refused


def ask(task: str, context: str = "") -> tuple[str, str]:
    """(provider, answer) from the first provider that answers; raises RuntimeError if none can."""
    content = (f"{task}\n\n---\n{context}" if context else task)[:MAX_TASK]
    tried = []
    for name, env, url, model in PROVIDERS:
        key = os.environ.get(env)
        if not key:
            continue
        try:
            r = httpx.post(url, timeout=90, headers={"Authorization": f"Bearer {key}"},
                           json={"model": model, "messages": [{"role": "user", "content": content}]})
            r.raise_for_status()
            answer = (r.json()["choices"][0]["message"]["content"] or "").strip()
            if answer:
                return name, answer
            tried.append(f"{name}: empty answer")
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            tried.append(f"{name}: {type(exc).__name__}")
    raise RuntimeError("no free cloud model answered (" + ("; ".join(tried) or "no keys set") + ")")


@ToolRegistry.register("ask_cloud")
class AskCloudTool(BaseTool):
    is_local = False  # cloud text: OpenJarvis's injection scan runs on the answer

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="ask_cloud",
            description=("Send one hard task to a stronger free cloud model (Gemini, then Groq, then "
                         "OpenRouter): long documents, multi-part design plans, hard maths or "
                         "reasoning you aren't sure of. The user is asked first, every time. Put only "
                         "what the task needs in context; never secrets or private files unasked."),
            parameters={"type": "object", "properties": {
                "task": {"type": "string", "description": "The question or job, self-contained."},
                "context": {"type": "string", "description": "Text the task needs (optional)."}},
                "required": ["task"]},
            category="network",
            timeout_seconds=300,
        )

    def execute(self, **params: Any) -> ToolResult:
        try:
            provider, answer = ask(str(params.get("task") or ""), str(params.get("context") or ""))
        except RuntimeError as exc:
            return ToolResult(tool_name="ask_cloud", success=False, content=str(exc))
        return ToolResult(tool_name="ask_cloud", content=f"[{provider}] {answer}",
                          metadata={"provider": provider})


@ToolRegistry.register("check_answer")
class CheckAnswerTool(BaseTool):
    is_local = False

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="check_answer",
            description=("When the user says 'check that' / 'are you sure?': send the question and your "
                         "last answer to a free cloud model to check the numbers, units and code clauses. "
                         "The user is asked first. Then say plainly whether it agreed and what differs."),
            parameters={"type": "object", "required": ["question", "answer"], "properties": {
                "question": {"type": "string"}, "answer": {"type": "string"}}},
            category="network", timeout_seconds=300)

    def execute(self, **p: Any) -> ToolResult:
        task = ("You are checking an engineering answer for a structural engineering student in India. "
                "Check every number, unit, formula and code clause (IS 456, IS 875 etc.). Reply in at most "
                "5 short lines: start with 'AGREES' or 'DISAGREES', then list only what is wrong and the "
                "correct value. Do not repeat what is right.")
        try:
            provider, verdict = ask(task, f"Question: {p.get('question', '')}\n\nAnswer: {p.get('answer', '')}")
        except RuntimeError as exc:
            return ToolResult(tool_name="check_answer", success=False, content=str(exc))
        return ToolResult(tool_name="check_answer", content=f"[{provider}] {verdict}")
