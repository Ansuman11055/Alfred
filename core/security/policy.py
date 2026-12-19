"""Hot-reloaded trust policy from vault/permissions.toml (L0-L3).

Only the user changes the level (scripts/trust.py, later the HUD/voice). Tools never can:
permissions.toml is write-protected in the gateway.
"""
import fnmatch
import os
import threading
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

import tomlkit

from shared.vault import vault_dir

LEVELS = ("L0", "L1", "L2", "L3")


@dataclass(frozen=True)
class Profile:
    level: str
    allowed_dirs: tuple[Path, ...]
    allow_web_search: bool
    allow_cad_mcp: bool
    allow_app_launch: bool
    allowed_apps: tuple[str, ...]  # lower-cased exe names
    require_confirm_on_write: bool
    require_confirm_every_call: bool
    l3_expires_in_sec: int | None = None


def expand(p: str) -> Path:
    # realpath resolves symlinks/junctions so a link inside an allowed dir can't escape it
    return Path(os.path.realpath(os.path.expanduser(p)))


def _norm(p: Path) -> str:
    return os.path.normcase(str(p)).replace("\\", "/")


def is_within(path: Path, root: Path) -> bool:
    a, b = _norm(path), _norm(root).rstrip("/")
    return a == b or a.startswith(b + "/")


def matches_glob(path: Path, pattern: str) -> bool:
    pat = os.path.normcase(os.path.expanduser(pattern)).replace("\\", "/")
    # fnmatch's '*' also crosses '/', so "**/x" behaves like "anything ending in /x"
    return fnmatch.fnmatchcase(_norm(path), pat) or fnmatch.fnmatchcase(_norm(path), "*/" + pat)


class Policy:
    def __init__(self, path: Path | None = None, clock=time.time) -> None:
        self.path = path or vault_dir() / "permissions.toml"
        self._clock = clock
        self._lock = threading.Lock()
        self._mtime_ns: int | None = None
        self._data: dict = {}

    def _data_now(self) -> dict:
        with self._lock:
            mtime = self.path.stat().st_mtime_ns
            if mtime != self._mtime_ns:
                self._data = tomllib.loads(self.path.read_text(encoding="utf-8"))
                self._mtime_ns = mtime
            return self._data

    @property
    def hitl_timeout_sec(self) -> int:
        return int(self._data_now()["general"].get("hitl_timeout_sec", 45))

    def _level(self, data: dict) -> tuple[str, int | None]:
        g = data["general"]
        level = g.get("active_level", "L1")
        if level not in LEVELS:
            return "L0", None  # a corrupt level fails closed
        if level == "L3":
            left = int(float(g.get("l3_expires_at", 0)) - self._clock())
            if left <= 0:
                return "L1", None  # expired elevation drops back to the default sandbox
            return "L3", left
        return level, None

    def active(self) -> Profile:
        data = self._data_now()
        level, left = self._level(data)
        p = data["profiles"][level]
        return Profile(
            level=level,
            allowed_dirs=tuple(expand(d) for d in p.get("allowed_dirs", [])),
            allow_web_search=bool(p.get("allow_web_search", False)),
            allow_cad_mcp=bool(p.get("allow_cad_mcp", False)),
            allow_app_launch=bool(p.get("allow_app_launch", False)),
            allowed_apps=tuple(a.lower() for a in p.get("allowed_apps", [])),
            require_confirm_on_write=bool(p.get("require_confirm_on_write", False)),
            require_confirm_every_call=bool(p.get("require_confirm_every_call", False)),
            l3_expires_in_sec=left,
        )

    def denylist(self) -> dict:
        d = self._data_now().get("hard_denylist", {})
        return {
            "globs": list(d.get("blocked_globs", [])),
            "dirs": [expand(x) for x in d.get("blocked_dirs", [])],
            "write_protected": list(d.get("write_protected", [])),
        }

    def set_level(self, level: str, ttl_sec: int | None = None) -> None:
        """User-side only (trust.py). Preserves the file's comments and layout."""
        if level not in LEVELS:
            raise ValueError(f"level must be one of {LEVELS}")
        with self._lock:
            doc = tomlkit.parse(self.path.read_text(encoding="utf-8"))
            doc["general"]["active_level"] = level
            if level == "L3":
                ttl = ttl_sec or int(doc["profiles"]["L3"].get("ttl_sec", 900))
                doc["general"]["l3_expires_at"] = self._clock() + ttl
            elif "l3_expires_at" in doc["general"]:
                del doc["general"]["l3_expires_at"]
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(tomlkit.dumps(doc), encoding="utf-8")
            os.replace(tmp, self.path)  # atomic: the server never reads a half-written file
            self._mtime_ns = None
