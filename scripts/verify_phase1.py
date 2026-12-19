"""Phase 1 exit gate. Exits 0 only if every check passes.

    uv run python scripts/verify_phase1.py

Restarts Alfred from cold with start_alfred.ps1, runs the live checks, then stops it with
stop_alfred.ps1. Needs Ollama running. Takes a few minutes.
"""
import json
import os
import subprocess
import sys
import threading
import time
import tomllib
import uuid
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shared.vault import local_tz, vault_dir

API = "http://127.0.0.1:8000"
OLLAMA = "http://127.0.0.1:11434"
_OJ_CONFIG = (ROOT / "core" / "config" / "openjarvis.toml").read_text(encoding="utf-8")
MODEL = tomllib.loads(_OJ_CONFIG)["intelligence"]["default_model"]
PS = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
results: list[bool] = []


def check(name, fn):
    try:
        ok, detail = fn()
    except Exception as exc:  # noqa: BLE001 - a crashing check is a failing check
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{' - ' + str(detail) if detail else ''}", flush=True)


def ask(text: str, stream: bool = False) -> str:
    body = {"model": MODEL, "stream": stream, "messages": [{"role": "user", "content": text}]}
    if not stream:
        r = httpx.post(f"{API}/v1/chat/completions", json=body, timeout=240)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    out = []
    with httpx.stream("POST", f"{API}/v1/chat/completions", json=body, timeout=240) as r:
        for line in r.iter_lines():
            if line.startswith("data: ") and line != "data: [DONE]":
                delta = json.loads(line[6:])["choices"][0].get("delta", {})
                out.append(delta.get("content") or "")
    return "".join(out)


def ports_open() -> list[int]:
    out = []
    for port in (8000, 8765):
        try:
            httpx.get(f"http://127.0.0.1:{port}/", timeout=1)
            out.append(port)
        except httpx.HTTPError:
            pass
    return out


# ---------------------------------------------------------------- checks

def unit_tests():
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, capture_output=True,
                       text=True, check=False)
    return r.returncode == 0, r.stdout.strip().splitlines()[-1]


def ollama_local_only():
    v = httpx.get(f"{OLLAMA}/api/version", timeout=5).json()["version"]
    log = Path(os.environ["LOCALAPPDATA"]) / "Ollama" / "server.log"
    cfg = [ln for ln in log.read_text(encoding="utf-8", errors="replace").splitlines()
           if "server config" in ln][-1]
    return ("OLLAMA_NO_CLOUD:true" in cfg and "OLLAMA_HOST:http://127.0.0.1" in cfg), f"ollama {v}"


def bench_report():
    rep = json.loads((vault_dir() / "bench_llm.json").read_text(encoding="utf-8"))
    w = next(r for r in rep["results"] if r["model"] == rep["winner"])
    detail = (f"winner {w['model']}: tools {w['tool_acc']:.0%}, hindi {w['hindi_acc']:.0%}, "
              f"{w['vram_gb']} GB")
    return w["fits_vram"] and w["hindi_acc"] >= 0.75 and w["tool_acc"] >= 0.75, detail


def cold_start():
    subprocess.run(PS + [str(ROOT / "scripts" / "stop_alfred.ps1")], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for m in httpx.get(f"{OLLAMA}/api/ps", timeout=5).json().get("models", []):
        httpx.post(f"{OLLAMA}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=30)
    time.sleep(2)
    t0 = time.perf_counter()
    # Output goes to a file, not a pipe: the background processes start_alfred launches inherit
    # the handle, and a pipe would then never close.
    log = vault_dir() / "logs" / "verify_start.log"
    log.parent.mkdir(exist_ok=True)
    with open(log, "w", encoding="utf-8") as fh:
        r = subprocess.run(PS + [str(ROOT / "scripts" / "start_alfred.ps1")], stdout=fh,
                           stderr=subprocess.STDOUT, check=False)
    last = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:]
    return r.returncode == 0, f"{time.perf_counter() - t0:.0f}s; {last}"


def first_reply_fast():
    t0 = time.perf_counter()
    ask("Good evening. One short sentence, please.")
    s = time.perf_counter() - t0
    return s < 10, f"{s:.1f}s"


def persona_and_date():
    text = ask("Who are you, and what is today's date?", stream=True)
    now = datetime.now(local_tz())
    has_date = now.strftime("%B") in text and str(now.day) in text
    return "Alfred" in text and has_date, text[:120]


def app_denied_at_l1():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "trust.py"), "set", "L1"], check=True,
                   capture_output=True)
    ask("Open Chrome now. No URL, just open the app.")
    from core.security.audit import AuditLog
    rows = [r for r in AuditLog().recent(10) if r[2] == "open_app"]
    return bool(rows) and rows[0][4] == "denied", rows[0] if rows else "no open_app call made"


def approval_round_trip():
    # A synthetic request through the same queue + HTTP routes the web chat's buttons use.
    from openjarvis.tools.approval_store import ApprovalStore

    from core.security.gateway import ApprovalQueueApprover
    from shared.schemas.security import PermissionRequest

    def decide(verb: str):
        def run():
            for _ in range(40):
                pending = httpx.get(f"{API}/v1/approvals/pending", timeout=5).json()["actions"]
                mine = [a for a in pending if a["payload"].get("tool_name") == "verify_phase1"]
                if mine:
                    httpx.post(f"{API}/v1/approvals/{mine[0]['id']}/{verb}", timeout=5)
                    return
                time.sleep(0.25)
        threading.Thread(target=run, daemon=True).start()

    approver = ApprovalQueueApprover(poll_sec=0.2)
    results_ = []
    for verb in ("approve", "deny"):
        decide(verb)
        req = PermissionRequest(request_id=uuid.uuid4().hex, agent_name="VERIFY",
                                tool_name="verify_phase1", action_category="read",
                                risk_level="LOW", target_resource="(test)", arguments_preview="{}")
        results_.append(approver.ask(req, timeout_sec=15)[0])
    ApprovalStore().close()
    return results_ == [True, False], f"approve->{results_[0]}, deny->{results_[1]}"


def memory_recall():
    # Two conflicting values: the newer one must win.
    old, new = (f"site-{uuid.uuid4().hex[:4]}" for _ in range(2))
    for code in (old, new):
        ask(f"Please remember: my current project code is {code}.")
        time.sleep(25)  # background fact extraction
    text = ask("What is my current project code?")
    return new in text and old not in text, f"expected {new}: {text[:120]}"


def audit_written():
    from core.security.audit import AuditLog
    rows = AuditLog().recent(50)
    return len(rows) > 0, f"{len(rows)} recent gateway decisions"


def news_cited():
    from core.digest.morning_brief import headlines, settings
    s = settings()["brief"]
    h = headlines(s["feeds"], 2)
    cited = [x for x in h if " - " in x["title"]]  # Google News titles end with " - Publisher"
    return len(cited) >= 3, f"{len(cited)} headlines with sources, e.g. {cited[0]['title'][:70]!r}"


def brief_with_calendar():
    from core.digest.morning_brief import gather
    facts = gather()
    ok = isinstance(facts.get("weather"), dict) and isinstance(facts.get("calendar"), list)
    return ok, f"calendar: {facts.get('calendar') if not isinstance(facts.get('calendar'), list) else str(len(facts['calendar'])) + ' event(s)'}"


def clean_stop():
    subprocess.run(PS + [str(ROOT / "scripts" / "stop_alfred.ps1")], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    left = ports_open()
    return not left and not (vault_dir() / "alfred_pids.json").exists(), f"ports open: {left}"


# The live checks talk to Alfred, whose memory service extracts facts from every exchange.
# Snapshot the user's fact file now and restore it after Alfred is stopped, so the gate never
# leaves test facts ("prefers one-sentence answers", fake project codes) in real memory.
FACTS = vault_dir() / "memory_facts.jsonl"
_facts_before = FACTS.read_bytes() if FACTS.exists() else None

check("unit tests (gateway L0-L3, TTL, injection, keeper, schemas, bus)", unit_tests)
check("Ollama local-only and cloud off", ollama_local_only)
check("LLM benchmark report", bench_report)
check("start_alfred.ps1 from cold", cold_start)
check("first reply after start < 10 s", first_reply_fast)
check("streaming reply as Alfred with today's date", persona_and_date)
check("open_app denied at L1 and audited", app_denied_at_l1)
check("approval queue approve + deny round trip", approval_round_trip)
check("fact remembered across conversations", memory_recall)
check("audit.db has gateway decisions", audit_written)
check("live news with sources", news_cited)
check("morning brief includes today's calendar", brief_with_calendar)
check("stop_alfred.ps1 stops everything", clean_stop)

if _facts_before is None:
    FACTS.unlink(missing_ok=True)
else:
    FACTS.write_bytes(_facts_before)

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
