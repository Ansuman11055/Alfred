"""Background tasks (PRD #62): requests Alfred works on while the user does something else, kept in
vault/tasks.json for the HUD's TASKS panel and for "it's done, sir"."""
import json
import threading
import time
import uuid

from shared.vault import vault_dir

_lock = threading.Lock()


def _path():
    return vault_dir() / "tasks.json"


def load() -> list[dict]:
    try:
        return json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(tasks: list[dict]) -> None:
    _path().write_text(json.dumps(tasks[-30:], ensure_ascii=False), encoding="utf-8")  # keep the last 30


def add(text: str) -> str:
    with _lock:
        tasks = load()
        tid = uuid.uuid4().hex[:8]
        tasks.append({"id": tid, "text": text, "status": "running", "started": time.time(), "result": "",
                      "announced": False})
        _save(tasks)
        return tid


def finish(tid: str, result: str, ok: bool = True) -> dict | None:
    with _lock:
        tasks = load()
        for t in tasks:
            if t["id"] == tid:
                t.update(status="done" if ok else "failed", result=result[:4000], ended=time.time())
                _save(tasks)
                return t
    return None


def unannounced() -> list[dict]:
    return [t for t in load() if t["status"] != "running" and not t["announced"]]


def mark_announced(tid: str) -> None:
    with _lock:
        tasks = load()
        for t in tasks:
            if t["id"] == tid:
                t["announced"] = True
        _save(tasks)


def running() -> list[dict]:
    return [t for t in load() if t["status"] == "running"]
