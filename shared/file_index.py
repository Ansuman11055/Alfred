"""Full-text index of the user's chosen folders, so Alfred can find files by what is inside
them (PRD FR-18). SQLite FTS5 in vault/file_index.db; folders in vault/file_index.toml.

Run `python -m shared.file_index` to update it: only new or changed files are read. The voice
daemon does this every 30 minutes while on standby, at low priority."""
import logging
import os
import re
import shutil
import sqlite3
import stat
import sys
import time
import tomllib
from pathlib import Path

from core.security.policy import Policy, expand, is_within, matches_glob
from shared.vault import vault_dir

DEFAULT = Path(__file__).resolve().parents[1] / "core" / "config" / "file_index_default.toml"
KINDS = {".pdf": "pdf", ".docx": "word", ".txt": "text", ".md": "text", ".csv": "text",
         ".log": "text", ".dxf": "drawing", ".dwg": "drawing", ".std": "staad"}
MAX_READ_BYTES = 50 * 2**20  # bigger files: name only
MAX_TEXT = 1_000_000  # characters kept per file
PDF_PAGES = 200
# OneDrive "online-only" files: reading them would download them, so they get name only.
logging.getLogger("pdfminer").setLevel(logging.ERROR)  # font warnings on odd PDFs, harmless
CLOUD_ONLY = getattr(stat, "FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS", 0x400000) | stat.FILE_ATTRIBUTE_OFFLINE


def settings() -> dict:
    path = vault_dir() / "file_index.toml"
    if not path.exists():
        shutil.copyfile(DEFAULT, path)
    return tomllib.loads(path.read_text(encoding="utf-8"))


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(vault_dir() / "file_index.db", timeout=30)
    con.execute("PRAGMA journal_mode=WAL")  # searches keep working while a scan writes
    con.execute("CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, size INTEGER, "
                "mtime REAL, kind TEXT)")
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS docs USING fts5(path UNINDEXED, name, body)")
    return con


def kind_of(path: Path) -> str:
    return KINDS.get(path.suffix.lower(), "other")


def text_of(path: Path, kind: str) -> str:
    """The searchable text inside a file; '' for kinds that are indexed by name only."""
    if kind == "pdf":
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            return "\n".join(p.extract_text() or "" for p in pdf.pages[:PDF_PAGES])
    if kind == "word":
        import docx
        d = docx.Document(str(path))
        cells = (c.text for t in d.tables for r in t.rows for c in r.cells)
        return "\n".join([p.text for p in d.paragraphs] + list(cells))
    if kind in ("text", "staad"):  # a STAAD .std is the model's plain-text input file
        with path.open(encoding="utf-8", errors="ignore") as f:
            return f.read(MAX_TEXT)
    if kind == "drawing" and path.suffix.lower() == ".dxf":
        import ezdxf
        doc = ezdxf.readfile(str(path))
        words = [layer.dxf.name for layer in doc.layers]
        for e in doc.modelspace().query("TEXT MTEXT"):
            words.append(e.plain_text() if e.dxftype() == "MTEXT" else e.dxf.text)
        return "\n".join(words)
    return ""


def blocked(path: Path, deny: dict) -> bool:
    return any(matches_glob(path, g) for g in deny["globs"]) or any(is_within(path, d) for d in deny["dirs"])


def walk(cfg: dict, deny: dict):
    skip = {s.lower() for s in cfg.get("skip", [])}
    for root in dict.fromkeys(expand(f) for f in cfg.get("folders", [])):
        if not root.is_dir():
            continue
        for here, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d.lower() not in skip and not d.startswith(".")]
            for name in files:
                path = Path(here) / name
                if not blocked(path, deny):
                    yield path


def scan(cfg: dict | None = None, deny: dict | None = None) -> dict:
    """Bring the index up to date. Returns counts of files read, dropped and seen."""
    cfg = cfg or settings()
    deny = deny if deny is not None else Policy().denylist()
    con = connect()
    known = {p: (s, m) for p, s, m in con.execute("SELECT path, size, mtime FROM files")}
    seen, read = set(), 0
    for path in walk(cfg, deny):
        try:
            st = path.stat()
        except OSError:
            continue
        key = str(path)
        seen.add(key)
        if known.get(key) == (st.st_size, st.st_mtime):
            continue
        kind = kind_of(path)
        body = ""
        if st.st_size <= MAX_READ_BYTES and not getattr(st, "st_file_attributes", 0) & CLOUD_ONLY:
            try:
                body = text_of(path, kind)[:MAX_TEXT]
            except Exception:  # noqa: BLE001  (a damaged file still gets its name indexed)
                body = ""
        with con:
            con.execute("DELETE FROM docs WHERE path = ?", (key,))
            con.execute("INSERT INTO docs (path, name, body) VALUES (?, ?, ?)",
                        (key, path.stem.replace("_", " ").replace("-", " "), body))
            con.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?)",
                        (key, st.st_size, st.st_mtime, kind))
        read += 1
    gone = [p for p in known if p not in seen]
    with con:
        for p in gone:
            con.execute("DELETE FROM docs WHERE path = ?", (p,))
            con.execute("DELETE FROM files WHERE path = ?", (p,))
    con.close()
    return {"read": read, "dropped": len(gone), "files": len(seen)}


def fts_query(text: str, any_word: bool = False) -> str:
    words = [w for w in re.findall(r"\w+", text.lower()) if len(w) > 1][:12]
    return (" OR " if any_word else " ").join(f'"{w}"' for w in words)


def search(query: str, kind: str | None = None, newer_than_days: float | None = None,
           limit: int = 8) -> list[dict]:
    """Best matches: name hits count five times a body hit. All words first, then any word."""
    con = connect()
    try:
        for any_word in (False, True):
            q = fts_query(query, any_word)
            if not q:
                return []
            sql = ("SELECT d.path, f.mtime, f.kind, snippet(docs, 2, '[', ']', '…', 14) "
                   "FROM docs d JOIN files f ON f.path = d.path WHERE docs MATCH ?")
            args: list = [q]
            if kind and kind != "any":
                sql += " AND f.kind = ?"
                args.append(kind)
            if newer_than_days:
                sql += " AND f.mtime >= ?"
                args.append(time.time() - float(newer_than_days) * 86400)
            rows = con.execute(sql + " ORDER BY bm25(docs, 0, 5.0, 1.0) LIMIT ?", [*args, limit]).fetchall()
            if rows:
                return [{"path": p, "modified": time.strftime("%Y-%m-%d", time.localtime(m)),
                         "kind": k, "snippet": s} for p, m, k, s in rows]
        return []
    finally:
        con.close()


def indexed(path: str | Path) -> str | None:
    """The stored path if this file is in the index (case-insensitive, as Windows is)."""
    con = connect()
    try:
        row = con.execute("SELECT path FROM files WHERE path = ? COLLATE NOCASE",
                          (str(expand(str(path))),)).fetchone()
        return row[0] if row else None
    finally:
        con.close()


def excerpt(path: str, query: str, limit: int = 6000, around: int = 400) -> str:
    """The passages of an indexed file around the query's words, merged, up to `limit` chars."""
    con = connect()
    try:
        row = con.execute("SELECT body FROM docs WHERE path = ? COLLATE NOCASE", (path,)).fetchone()
    finally:
        con.close()
    body = (row or [""])[0]
    if not body:
        return ""
    words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 2]
    hits = sorted(m.start() for w in words for m in re.finditer(re.escape(w), body.lower()))
    if not hits:
        return body[: limit // 2]
    spans: list[list[int]] = []
    for h in hits:
        a, b = max(0, h - around), min(len(body), h + around)
        if spans and a <= spans[-1][1]:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    out, used = [], 0
    for a, b in spans:
        piece = body[a:b].strip()
        if used + len(piece) > limit:
            break
        out.append(piece)
        used += len(piece)
    return "\n…\n".join(out)


if __name__ == "__main__":
    started = time.time()
    counts = scan()
    print(f"file index: {counts} in {time.time() - started:.0f} s", file=sys.stderr)
