"""What Alfred remembers, under the user's control (PRD #61): recall past conversations, list the
facts he has stored about the user, and forget some of them (the gateway asks first)."""
import sqlite3
from datetime import datetime
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.memory.store import _cross_process_lock
from openjarvis.tools._stubs import BaseTool, ToolSpec

from core.memory import AlfredFactStore, newest_per_subject
from shared.reminders import TZ
from shared.vault import vault_dir


def _spec(name: str, description: str, properties: dict, required: list[str]) -> ToolSpec:
    return ToolSpec(name=name, description=description, category="memory", timeout_seconds=15,
                    parameters={"type": "object", "properties": properties, "required": required})


def recall(query: str, limit: int = 5) -> list[tuple[str, str, str]]:
    """(date, what the user asked, what Alfred said) for past conversations matching the query."""
    words = [w for w in "".join(c if c.isalnum() else " " for c in query).split() if len(w) > 2]
    if not words:
        return []
    con = sqlite3.connect(vault_dir() / "traces.db", timeout=5)
    try:
        rows = con.execute(
            "SELECT t.started_at, t.query, t.result FROM traces_fts f JOIN traces t ON t.trace_id = f.trace_id "
            "WHERE traces_fts MATCH ? ORDER BY t.started_at DESC LIMIT ?",
            (" OR ".join(f'"{w}"' for w in words), limit)).fetchall()
    finally:
        con.close()
    return [(datetime.fromtimestamp(ts, TZ).strftime("%d %b %H:%M"), q or "", (r or "")[:300]) for ts, q, r in rows]


def forget(phrase: str, store: AlfredFactStore | None = None) -> int:
    """Delete stored facts containing the phrase; returns how many."""
    store, key = store or AlfredFactStore(), phrase.lower().strip()
    if not key:
        return 0
    # The store has no delete; do it under its own file lock, as its clear() does.
    with store._lock, _cross_process_lock(store._lock_path()):
        store._sync_from_disk_locked()
        before = len(store._facts)
        store._facts = [f for f in store._facts if key not in f.text.lower()]
        store._flush()
        return before - len(store._facts)


@ToolRegistry.register("recall")
class RecallTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return _spec("recall", "Search past conversations with the user ('what did we decide about the "
                     "footing last week?'). Returns dates, what they asked and what you said.",
                     {"query": {"type": "string", "description": "Key words, e.g. 'footing M25'."}}, ["query"])

    def execute(self, **p: Any) -> ToolResult:
        rows = recall(str(p.get("query") or ""))
        return ToolResult(tool_name="recall", content="\n".join(
            f"{d} | asked: {q} | you said: {r}" for d, q, r in rows) or "Nothing found in past conversations.")


@ToolRegistry.register("memory_list")
class MemoryListTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return _spec("memory_list", "List what you have remembered about the user ('what do you know about "
                     "me?'), optionally only facts containing a word.",
                     {"about": {"type": "string"}}, [])

    def execute(self, **p: Any) -> ToolResult:
        about = str(p.get("about") or "").lower()
        facts = [f.text for f in newest_per_subject(AlfredFactStore().list()) if about in f.text.lower()]
        return ToolResult(tool_name="memory_list", content="\n".join(f"- {t}" for t in facts[-40:])
                          or "Nothing remembered" + (f" about '{about}'." if about else "."))


@ToolRegistry.register("memory_forget")
class MemoryForgetTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return _spec("memory_forget", "Forget every remembered fact containing a phrase ('forget that I "
                     "like Spotify' -> phrase 'Spotify'). The user is asked first.",
                     {"phrase": {"type": "string"}}, ["phrase"])

    def execute(self, **p: Any) -> ToolResult:
        n = forget(str(p.get("phrase") or ""))
        return ToolResult(tool_name="memory_forget", content=f"Forgot {n} fact{'s' * (n != 1)}.")
