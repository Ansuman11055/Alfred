"""Gateway decisions, appended to vault/audit.db next to OpenJarvis's own security_events table."""
import sqlite3
import threading
from pathlib import Path

from shared.schemas import now_utc
from shared.vault import vault_dir


class AuditLog:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or vault_dir() / "audit.db"
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS gateway_decisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                trust_level TEXT NOT NULL,
                agent_name TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                target TEXT NOT NULL,
                decision TEXT NOT NULL,      -- allowed | denied | approved | rejected
                decided_by TEXT NOT NULL,    -- policy | hud_click | terminal | timeout_deny | ...
                reason TEXT NOT NULL DEFAULT ''
            )"""
        )
        self._conn.commit()

    def write(self, *, trust_level: str, agent_name: str, tool_name: str, target: str,
              decision: str, decided_by: str, reason: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO gateway_decisions (timestamp, trust_level, agent_name, tool_name,"
                " target, decision, decided_by, reason) VALUES (?,?,?,?,?,?,?,?)",
                (now_utc().isoformat(), trust_level, agent_name, tool_name, target[:500],
                 decision, decided_by, reason[:500]),
            )
            self._conn.commit()

    def since(self, iso_utc: str) -> list[tuple]:
        """(tool_name, decision, decided_by) of every decision at or after iso_utc."""
        with self._lock:
            return self._conn.execute(
                "SELECT tool_name, decision, decided_by FROM gateway_decisions WHERE timestamp >= ?"
                " ORDER BY id", (iso_utc,)).fetchall()

    def recent(self, n: int = 20) -> list[tuple]:
        with self._lock:
            return self._conn.execute(
                "SELECT timestamp, trust_level, tool_name, target, decision, decided_by"
                " FROM gateway_decisions ORDER BY id DESC LIMIT ?", (n,)).fetchall()
