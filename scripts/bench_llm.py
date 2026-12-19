"""Pick Alfred's default LLM: tool calling, Hindi/Hinglish understanding, speed, VRAM.

    uv run python scripts/bench_llm.py gemma4:e4b qwen3.5:9b [--apply]

Talks to Ollama directly with Alfred's real persona and tool schemas. Writes
vault/bench_llm.json; --apply sets the winner as default_model in core/config/openjarvis.toml.
"""
import argparse
import json
import os
import statistics
import sys
import time
import tomllib
from pathlib import Path

import httpx
import tomlkit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import core.tools  # noqa: F401  registers open_app
from shared.vault import vault_dir

OLLAMA = "http://127.0.0.1:11434"
CONFIG = ROOT / "core" / "config" / "openjarvis.toml"
VRAM_LIMIT_GB = 6.0  # leaves ~2 GB for AutoCAD / STAAD (PRD 2.2)
NUM_CTX = int(os.environ.get("JARVIS_NUM_CTX", "16384"))  # same context OpenJarvis requests
WS = (Path.home() / "AlfredWorkspace").as_posix()

# (prompt, expected tool or None, check on arguments)
TOOL_TASKS = [
    ("Open Chrome for me.", "open_app", lambda a: a.get("app", "").lower() == "chrome.exe"),
    ("Please open VS Code.", "open_app", lambda a: a.get("app", "").lower() == "code.exe"),
    ("Search the web for the latest amendment to IS 456.", "web_search",
     lambda a: "456" in a.get("query", "")),
    (f"Read the file {WS}/notes.txt", "file_read", lambda a: "notes.txt" in a.get("path", "")),
    ("क्रोम खोल दो", "open_app", lambda a: a.get("app", "").lower() == "chrome.exe"),
    (f"mere workspace wali file padh do: {WS}/notes.txt", "file_read",
     lambda a: "notes.txt" in a.get("path", "")),
    ("aaj ki top tech news search karo", "web_search", lambda a: bool(a.get("query"))),
    ("What is 12 times 12?", None, None),
    ("Thanks Alfred, that's all for now.", None, None),
]

# (question, any of these lowercase words must appear in an English answer)
HINDI_QA = [
    ("भारत की राजधानी क्या है?", ["delhi"]),
    ("Beam mein bending moment kya hota hai? ek line mein batao", ["bend", "moment"]),
    ("M25 concrete ki characteristic compressive strength kitni hoti hai?", ["25"]),
    ("सीमेंट और कंक्रीट में क्या अंतर है?", ["cement"]),
]


def tool_schemas() -> list[dict]:
    import openjarvis.tools  # noqa: F401
    from openjarvis.core.registry import ToolRegistry
    from openjarvis.tools._stubs import ToolExecutor
    names = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["tools"]["enabled"].split(",")
    tools = []
    for n in names:
        cls = ToolRegistry.get(n.strip())
        tools.append(cls() if isinstance(cls, type) else cls)
    return ToolExecutor(tools).get_openai_tools()


def persona() -> str:
    return tomllib.loads(CONFIG.read_text(encoding="utf-8"))["agent"]["default_system_prompt"]


def chat(c: httpx.Client, model: str, user: str, tools=None) -> dict:
    body = {"model": model, "stream": False, "think": False, "options": {"num_ctx": NUM_CTX},
            "messages": [{"role": "system", "content": persona()},
                         {"role": "user", "content": user}]}
    if tools:
        body["tools"] = tools
    r = c.post(f"{OLLAMA}/api/chat", json=body, timeout=600)
    r.raise_for_status()
    return r.json()


def english(text: str) -> bool:
    letters = [ch for ch in text if ch.isalpha()]
    return bool(letters) and sum(ch.isascii() for ch in letters) / len(letters) >= 0.9


def ttft_ms(c: httpx.Client, model: str) -> float:
    body = {"model": model, "stream": True, "think": False, "options": {"num_ctx": NUM_CTX},
            "messages": [{"role": "user", "content": "Say good evening in five words."}]}
    t0 = time.perf_counter()
    with c.stream("POST", f"{OLLAMA}/api/chat", json=body, timeout=600) as r:
        for line in r.iter_lines():
            if line and json.loads(line).get("message", {}).get("content"):
                return (time.perf_counter() - t0) * 1000
    return float("inf")


def gpu_used_gb() -> float:
    # Ollama's /api/ps under-reports VRAM with its llama-server runner; ask the driver.
    import pynvml
    pynvml.nvmlInit()
    try:
        return pynvml.nvmlDeviceGetMemoryInfo(pynvml.nvmlDeviceGetHandleByIndex(0)).used / 1e9
    finally:
        pynvml.nvmlShutdown()


def unload_all(c: httpx.Client) -> None:
    for m in c.get(f"{OLLAMA}/api/ps").json().get("models", []):
        c.post(f"{OLLAMA}/api/generate", json={"model": m["name"], "keep_alive": 0})
    time.sleep(2)


def bench(model: str) -> dict:
    with httpx.Client() as c:
        unload_all(c)
        base_gb = gpu_used_gb()
        t0 = time.perf_counter()
        first = chat(c, model, "Hello.")  # loads the model
        load_s = time.perf_counter() - t0
        tools = tool_schemas()

        tool_ok, details = 0, []
        for prompt, want, check in TOOL_TASKS:
            msg = chat(c, model, prompt, tools)["message"]
            calls = msg.get("tool_calls") or []
            got = calls[0]["function"]["name"] if calls else None
            args = calls[0]["function"].get("arguments", {}) if calls else {}
            ok = got == want and (want is None or check(args))
            tool_ok += ok
            details.append({"prompt": prompt, "want": want, "got": got, "args": args, "ok": ok})

        hindi_ok = 0
        for q, keys in HINDI_QA:
            ans = chat(c, model, q)["message"]["content"]
            ok = english(ans) and any(k in ans.lower() for k in keys)
            hindi_ok += ok
            details.append({"prompt": q, "answer": ans[:200], "ok": ok})

        ttfts = [ttft_ms(c, model) for _ in range(3)]
        tps = first.get("eval_count", 0) / max(first.get("eval_duration", 1) / 1e9, 1e-9)
        vram = gpu_used_gb() - base_gb  # model weights + KV cache, while loaded
        unload_all(c)  # free VRAM for the next model
    return {"model": model, "load_s": round(load_s, 1),
            "tool_acc": tool_ok / len(TOOL_TASKS), "hindi_acc": hindi_ok / len(HINDI_QA),
            "ttft_ms": round(statistics.median(ttfts)), "tokens_per_s": round(tps, 1),
            "vram_gb": round(vram, 2), "base_gpu_gb": round(base_gb, 2), "details": details}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="+")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    results = [bench(m) for m in a.models]
    max_tps = max(r["tokens_per_s"] for r in results) or 1
    for r in results:
        r["fits_vram"] = r["vram_gb"] <= VRAM_LIMIT_GB
        r["score"] = round(0.5 * r["tool_acc"] + 0.3 * r["hindi_acc"]
                           + 0.2 * r["tokens_per_s"] / max_tps, 3)
    eligible = [r for r in results if r["fits_vram"]] or results
    winner = max(eligible, key=lambda r: r["score"])["model"]

    print(f"{'model':<16}{'tools':>7}{'hindi':>7}{'ttft ms':>9}{'tok/s':>8}{'VRAM GB':>9}"
          f"{'load s':>8}{'score':>7}")
    for r in results:
        print(f"{r['model']:<16}{r['tool_acc']:>7.0%}{r['hindi_acc']:>7.0%}{r['ttft_ms']:>9}"
              f"{r['tokens_per_s']:>8}{r['vram_gb']:>9}{r['load_s']:>8}{r['score']:>7}")
    for r in results:
        for d in r["details"]:
            if not d["ok"]:
                print(f"  [{r['model']}] miss: {d['prompt'][:60]!r} -> "
                      f"{d.get('got', d.get('answer', ''))!r}")
    print(f"winner: {winner}")

    report = {"winner": winner, "vram_limit_gb": VRAM_LIMIT_GB, "results": results,
              "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    (vault_dir() / "bench_llm.json").write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                                encoding="utf-8")
    if a.apply:
        doc = tomlkit.parse(CONFIG.read_text(encoding="utf-8"))
        doc["intelligence"]["default_model"] = winner
        CONFIG.write_text(tomlkit.dumps(doc), encoding="utf-8")
        print(f"default_model set to {winner} in {CONFIG.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
