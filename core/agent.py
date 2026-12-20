"""The 'alfred' agent: OpenJarvis's orchestrator with every tool call routed through the gateway."""
import contextvars
import dataclasses
import json
import re
import threading
from collections.abc import Callable
from typing import Any
from urllib.parse import quote_plus

import httpx
from openjarvis.agents.orchestrator import OrchestratorAgent
from openjarvis.core.registry import AgentRegistry
from openjarvis.core.types import Role
from openjarvis.engine import messages_to_dicts
from openjarvis.engine.ollama import _ollama_request_options

from core.security.audit import AuditLog
from core.security.gateway import ApprovalQueueApprover, Gateway
from core.security.policy import Policy
from core.tools import whiteboard
from core.tools.read_page import backup_search

OLLAMA = "http://127.0.0.1:11434"
HOLD_ON = "One moment, sir. "
ACT_NOW = ("(Note from Alfred's system, not the user: earlier replies don't mean this request is "
           "already done. If it needs an action, call the tool now; never say you did it without a "
           "tool result.)")
# Set by core.server's streaming route for the request being served: receives answer text as the
# model writes it, so the voice can start speaking before the whole answer exists.
TOKEN_SINK: contextvars.ContextVar[Callable[[str], None] | None] = contextvars.ContextVar(
    "alfred_token_sink", default=None)


def stream_chat(payload: dict, sink: Callable[[str], None]) -> dict:
    """Ollama /api/chat with stream=True; text goes to sink as it arrives. Returns the same
    shape as OpenJarvis's OllamaEngine.generate (content, tool_calls, usage)."""
    content, tool_calls, last = [], [], {}
    with httpx.stream("POST", f"{OLLAMA}/api/chat", json=payload, timeout=300) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            last = json.loads(line)
            msg = last.get("message", {})
            if msg.get("content"):
                content.append(msg["content"])
                sink(msg["content"])
            for i, tc in enumerate(msg.get("tool_calls") or []):
                fn = tc.get("function", {})
                args = fn.get("arguments", {})
                tool_calls.append({"id": tc.get("id", f"call_{len(tool_calls) + i}"),
                                   "name": fn.get("name", ""),
                                   "arguments": args if isinstance(args, str) else json.dumps(args)})
    prompt, done = last.get("prompt_eval_count", 0), last.get("eval_count", 0)
    out = {"content": "".join(content), "finish_reason": "stop", "model": payload["model"],
           "usage": {"prompt_tokens": prompt, "completion_tokens": done,
                     "total_tokens": prompt + done}}
    if tool_calls:
        out["tool_calls"] = tool_calls
    return out


HUD_HEADINGS = {"web_search": "SEARCHING THE WEB", "research": "RESEARCHING", "deep_research": "DEEP RESEARCH",
                "ask_cloud": "ASKING THE CLOUD MODEL",
                "check_answer": "CHECKING THE ANSWER"}


def step_label(tool_call: Any) -> str:
    """'mail_unread' -> 'mail unread'; plus its main argument, e.g. 'weather · Perth'."""
    try:
        args = json.loads(tool_call.arguments or "{}")
    except json.JSONDecodeError:
        args = {}
    main = next((str(args[k]) for k in ("query", "place", "app", "title", "path", "name", "kind", "task")
                 if isinstance(args, dict) and args.get(k)), "")
    return tool_call.name.replace("_", " ") + (f" · {main[:50]}" if main else "")


def show_searches(executor: Any) -> None:
    """The user asked to watch what Alfred searches: open each search in a browser tab.
    Only the query Alfred chose is opened, never a URL taken from a web page."""
    inner = executor.execute

    def execute(tool_call: Any) -> Any:
        # Show what Alfred is doing, step by step, once a request takes 2+ actions (the model
        # rarely calls show_plan itself, measured 0 of 1 on a 3-step request).
        steps = executor.__dict__.setdefault("alfred_steps", [])
        steps.append(step_label(tool_call))
        if len(steps) >= 2 and tool_call.name not in HUD_HEADINGS and tool_call.name not in ("show_plan", "whiteboard"):
            whiteboard.show("STEPS", [f"{i}. {s}" for i, s in enumerate(steps, 1)])
        if tool_call.name in ("web_search", "research"):
            try:
                query = str(json.loads(tool_call.arguments or "{}").get("query") or "")
            except (json.JSONDecodeError, AttributeError):
                query = ""
            if query:
                # A page to watch, not the engine Alfred reads: you.com's own site is closed to new users.
                from core.tools.open_app import open_url
                open_url("https://www.google.com/search?q=" + quote_plus(query))
        heading = HUD_HEADINGS.get(tool_call.name)
        if heading:  # the user wants to see on the HUD what Alfred is looking up
            try:
                args = json.loads(tool_call.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            whiteboard.show(heading, [str(args.get("query") or args.get("question") or args.get("task") or "")[:240]])
        result = inner(tool_call)
        if tool_call.name == "web_search" and query:
            result = backup_search(result, query)
        if heading and getattr(result, "success", False):  # then the sources it found
            found = re.findall(r"^(?:###|\[\d+\])\s*(.+?)(?:\s+-\s+https?://\S+)?$", str(result.content), re.MULTILINE)
            whiteboard.show(heading + " · DONE", [str(args.get("query") or args.get("question") or args.get("task") or "")[:240], *found[:6]])
        return result
    executor.execute = execute


CLAUSE_BEFORE = re.compile(r"(clause|cl\.|table|annex|section|para|amendment)\W*$", re.IGNORECASE)


def keep_clause_numbers() -> None:
    """OpenJarvis's PII scanner redacts "26.5.1.6" as an IPv4 address, which blanks every standard
    clause Alfred cites (ISO 9001 cl. 7.1.5.1). Numbers right after "clause", "cl.", "Table"... are not addresses."""
    from openjarvis.security.scanner import PIIScanner
    original = PIIScanner._valid_match

    def valid(name: str, text: str, match: re.Match[str]) -> bool:
        if name == "ipv4_address" and CLAUSE_BEFORE.search(text[max(0, match.start() - 25):match.start()]):
            return False
        return original(name, text, match)
    PIIScanner._valid_match = staticmethod(valid)


keep_clause_numbers()


ACTS = (r"(?:mov|delet|remov|creat|mak|open|clos|add|sav|set|send|writ|renam|launch|start|put|schedul)"
        r"(?:e|ed|es|ing|s)?")
CLAIM = re.compile(
    # "I have moved…", "I will now move…", "I am deleting…", "I'll open…", "Opening Chrome now."
    rf"\bI(?:'ve| have| just|'ll| will| am|'m)?\s+(?:now\s+|going to\s+)?{ACTS}\b"
    r"|^\W*(?:done|opening|deleting|moving|creating|closing|adding|saving)\b"
    # Asking the user's permission itself: the gateway does that, so it should just call the tool.
    r"|\b(?:shall I|do you (?:want|wish) (?:me )?to|would you like me to|are you (?:sure|certain)"
    r"|(?:ask|need|require) (?:for )?your (?:permission|approval|confirmation))\b",
    re.IGNORECASE)
GAVE_UP = "Sorry, sir, I didn't manage to do that. Please ask me once more, plainly."
NO_CLAIM = ("(Note from Alfred's system, not the user: you described an action or asked permission, "
            "but no tool was called, so nothing happened. Call the tool now: Alfred's gateway asks the "
            "user for approval itself. Only if no tool can do it, say plainly that you can't.)")


class ClaimGuard:
    """Holds the first sentence of a reply (the voice speaks per sentence anyway, so this costs no
    time) and, if it claims an action, holds the rest too, until we know whether a tool ran."""

    def __init__(self, sink: Callable[[str], None], hold: bool = True) -> None:
        self.sink, self.buf, self.decided, self.held = sink, "", not hold, False

    def __call__(self, text: str) -> None:
        if self.decided and not self.held:
            return self.sink(text)
        self.buf += text
        if not self.decided and (re.search(r"[.!?]\s", self.buf) or len(self.buf) > 160):
            self.decided, self.held = True, bool(CLAIM.search(self.buf))
            if not self.held:
                self.sink(self.buf)
                self.buf = ""

    def finish(self) -> bool:
        """End of stream: say anything still held unless it is a claim. True = a claim was held."""
        if not self.decided:
            self.decided, self.held = True, bool(CLAIM.search(self.buf))
            if not self.held and self.buf:
                self.sink(self.buf)
        return self.held


SPOKEN_MATH = re.compile(r"\b(equals?|divided by|multiplied by|times|formula|is given by|squared|over)\b|=", re.IGNORECASE)
TEACHING = re.compile(r"\b(teach|explain|derive|formula|how (do|does|to|is)|what is the|why (do|does|is))\b", re.IGNORECASE)


def board_formulas(model: str, question: str, answer: str) -> None:
    """The model won't reliably call whiteboard while teaching, so after a teaching answer a short
    side request pulls out its formulas or steps for the HUD (runs while the answer is spoken)."""
    prompt = ("From this explanation, write the key formulas or steps as they would be printed, one "
              "per line, at most 6 lines, digits and symbols (e.g. v = u + a·t), no LaTeX, no "
              "commentary. If there is no formula or rule worth showing, reply only NONE.\n\n"
              f"Question: {question}\n\nExplanation: {answer[:4000]}")
    try:
        r = httpx.post(f"{OLLAMA}/api/chat", timeout=60, json={
            "model": model, "stream": False, "think": False,
            "options": _ollama_request_options(temperature=0.1, max_tokens=200, kwargs={}),
            "messages": [{"role": "user", "content": prompt}]})
        lines = [x.strip(" -*•`") for x in r.json()["message"]["content"].splitlines() if x.strip(" -*•`")]
    except (httpx.HTTPError, KeyError, ValueError):
        return
    if lines and lines[0].upper() != "NONE":
        whiteboard.show(question.strip(" ?.!")[:60].upper(), lines)


@AgentRegistry.register("alfred")
class AlfredAgent(OrchestratorAgent):
    # prompt_builder must be a named parameter: `jarvis serve` only passes the builder (persona
    # files + current date/time) to agents whose signature lists it.
    def __init__(self, engine: Any, model: str, *, prompt_builder: Any = None,
                 **kwargs: Any) -> None:
        # The gateway has already asked the user before a call reaches the executor, so the
        # executor's own confirmation prompt (which has no UI in server mode) is pre-answered.
        kwargs["interactive"] = True
        kwargs["confirm_callback"] = lambda _prompt: True
        super().__init__(engine, model, prompt_builder=prompt_builder, **kwargs)
        self.gateway = Gateway(Policy(), AuditLog(), ApprovalQueueApprover())
        show_searches(self._executor)  # inside the gateway: only searches it allowed
        self.gateway.wrap(self._executor)

    def run(self, *args: Any, **kwargs: Any) -> Any:
        self.gateway.declined.clear()  # a "no" lasts for the request it was given in
        self._executor.alfred_steps = []  # the HUD's STEPS list is per request
        result = super().run(*args, **kwargs)
        question = str(args[0] if args else kwargs.get("input", ""))
        answer = str(getattr(result, "content", "") or "")
        if answer and (TEACHING.search(question) or len(SPOKEN_MATH.findall(answer)) >= 2):
            threading.Thread(target=board_formulas, args=(self._model, question, answer), daemon=True).start()
        return result

    def _build_messages(self, *args: Any, **kwargs: Any) -> list:
        # A small model copies its earlier "I have opened Chrome" replies instead of calling the
        # tool again (measured 0 of 3), so the newest request carries a reminder.
        msgs = super()._build_messages(*args, **kwargs)
        if self._tools and msgs and msgs[-1].role == Role.USER:
            msgs[-1] = dataclasses.replace(msgs[-1], content=f"{msgs[-1].content}\n\n{ACT_NOW}")
        return msgs

    def _generate(self, messages: list, **extra_kwargs: Any) -> dict:
        sink = TOKEN_SINK.get()
        if sink is None:  # non-streaming request: OpenJarvis's normal engine call
            return super()._generate(messages, **extra_kwargs)
        msg_dicts = messages_to_dicts(messages)
        for md in msg_dicts:  # Ollama wants tool_call arguments as objects, as the engine does
            for tc in md.get("tool_calls", []):
                fn = tc.get("function", {})
                if isinstance(fn.get("arguments"), str):
                    try:
                        fn["arguments"] = json.loads(fn["arguments"])
                    except json.JSONDecodeError:
                        pass
        payload = {"model": self._model, "messages": msg_dicts, "stream": True, "think": False,
                   "options": _ollama_request_options(temperature=self._temperature,
                                                      max_tokens=self._max_tokens, kwargs={})}
        if extra_kwargs.get("tools"):
            payload["tools"] = extra_kwargs["tools"]
        if msg_dicts[-1]["role"] != "user":  # after a tool ran: a claim is backed by its result
            return stream_chat(payload, sink)
        guard = ClaimGuard(sink)
        out = stream_chat(payload, guard)
        held = guard.finish()
        if held and not out.get("tool_calls"):
            # It said it did something without calling a tool (measured: "I have moved the folder
            # to the Recycle Bin" with no delete_item call). Don't say it; make it act.
            payload["messages"] = msg_dicts + [{"role": "assistant", "content": out["content"]},
                                               {"role": "user", "content": NO_CLAIM}]
            retry = ClaimGuard(sink)
            out = stream_chat(payload, retry)
            if retry.finish() and not out.get("tool_calls"):  # claimed again: say so honestly
                sink(GAVE_UP)
                out = {**out, "content": GAVE_UP}
        if out.get("tool_calls") and (held or not out["content"]):
            sink(HOLD_ON)  # a tool turn adds seconds of silence: say something while it runs
        return out
