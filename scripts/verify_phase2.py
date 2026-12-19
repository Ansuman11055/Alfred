"""Phase 2 exit gate (PRD Â§6, Phase 2). Exits 0 only if every counted check passes.

    uv run python scripts/verify_phase2.py

Restarts Alfred without its voice process (this script runs its own voice loop in-process, fed
with synthetic speech, so the two don't fight over the GPU), then stops everything at the end.
Wake words, claps in a real room and Hindi transcription still need a live person; see the PRD.
"""
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import voice_selftest as selftest

from shared.schemas.events import AssistantState
from shared.vault import vault_dir
from voice_daemon import daemon as D

PS = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
QUESTIONS = ["What is two plus two?", "What is the capital of France?", "Say good morning.",
             "Name a prime number above ten.", "What colour is the sky?"]
results: list[bool] = []


def check(name, fn, counted=True):
    try:
        ok, detail = fn()
    except Exception as exc:  # noqa: BLE001 - a crashing check is a failing check
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    if counted:
        results.append(ok)
    tag = ("PASS" if ok else "FAIL") if counted else "SKIP"
    print(f"[{tag}] {name}{' - ' + str(detail) if detail else ''}", flush=True)


def unit_tests():
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_clap.py",
                        "tests/test_voice_phrases.py", "tests/test_streaming.py",
                        "tests/test_stt_filter.py"],
                       cwd=ROOT, capture_output=True, text=True, check=False)
    return r.returncode == 0, r.stdout.strip().splitlines()[-1]


def start_without_voice():
    subprocess.run(PS + [str(ROOT / "scripts" / "stop_alfred.ps1")], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log = vault_dir() / "logs" / "verify2_start.log"
    with open(log, "w", encoding="utf-8") as fh:  # a file, not a pipe: children inherit it
        r = subprocess.run(PS + [str(ROOT / "scripts" / "start_alfred.ps1"), "-NoVoice"],
                           stdout=fh, stderr=subprocess.STDOUT, check=False)
    return r.returncode == 0, log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1]


def latency(d):
    stop_to_audio = []
    for q in QUESTIONS:
        out = selftest.main(q, d=d)
        if "latency_ms" not in out:
            return False, f"no reply to {q!r}: {out}"
        stop_to_audio.append(out["latency_ms"] - D.END_SILENCE_S * 1000)  # PRD: vad_stop -> audio
    p50 = statistics.median(stop_to_audio)
    return p50 <= 1200, (f"p50 {p50:.0f} ms (vad_stop -> first audio), runs "
                         f"{[round(x) for x in stop_to_audio]}; +{D.END_SILENCE_S * 1000:.0f} ms pause "
                         f"detection from when you stop talking")


def hindi_reply(d):
    spoken: list[str] = []
    d.speaker.say = lambda text: spoken.append(text) or True
    d.history.clear()
    d.turn_id += 1
    d.reply("à¤†à¤œ à¤®à¤‚à¤¡à¥€ à¤•à¤¾ à¤®à¥Œà¤¸à¤® à¤•à¥ˆà¤¸à¤¾ à¤¹à¥ˆ?", d.turn_id)  # runs in this thread
    text = " ".join(spoken)
    devanagari = any("à¤€" <= ch <= "à¥¿" for ch in text)
    return bool(text) and not devanagari, text[:110]


def barge_in(d):
    """While Alfred talks: on speakers, his own voice reaching the mic must never interrupt him;
    on headphones, the user talking must interrupt within 1 s. (PRD change #26.)"""
    say = lambda t: selftest.speech(d, t)
    echo = say("The weather in Delhi is mainly clear with a temperature of fourteen degrees, "
               "and tomorrow looks sunny and warm, sir.")
    user = say("Stop, what about Shimla?")

    def first_interrupt(audio, headphones):
        D.headphones_active = lambda: headphones
        d.state = AssistantState.SPEAKING
        d.barge.clear()
        for i in range(0, len(audio) - D.FRAME, D.FRAME):
            d.on_frame(audio[i:i + D.FRAME])
            if d.state == AssistantState.LISTENING:
                return i / D.SR
        return None

    on_speakers = first_interrupt(echo, headphones=False)
    on_headphones = first_interrupt(user, headphones=True)
    ok = on_speakers is None and on_headphones is not None and on_headphones <= 1.0
    return ok, (f"speakers, his own voice: {'no interruption' if on_speakers is None else f'interrupted at {on_speakers:.1f} s'}"
                f"; headphones, user talking: {'never' if on_headphones is None else f'interrupted after {on_headphones:.1f} s'}")


def kill_under_1_5s():
    pids = [int(p) for p in json.loads(
        (vault_dir() / "alfred_pids.json").read_text(encoding="utf-8")).values()]
    procs = []
    for pid in pids:
        try:
            p = psutil.Process(pid)
            procs += [p, *p.children(recursive=True)]
        except psutil.NoSuchProcess:
            pass
    child = subprocess.Popen(
        [sys.executable, "-c", ("import time; from voice_daemon.daemon import stop_everything; "
                                "print(time.time(), flush=True); stop_everything()")],
        cwd=ROOT, stdout=subprocess.PIPE, text=True)
    t0 = float(child.stdout.readline())  # the moment the kill fires (after imports)
    _gone, alive = psutil.wait_procs(procs, timeout=5)
    took = time.time() - t0
    return not alive and took < 1.5, f"{len(procs)} processes gone in {took:.2f} s"


# Replies go through the server, whose memory service extracts facts: keep the user's facts.
FACTS = vault_dir() / "memory_facts.jsonl"
_facts_before = FACTS.read_bytes() if FACTS.exists() else None
try:
    check("unit tests (claps, desk knock, phrases, streaming)", unit_tests)
    check("start Alfred (no voice process) from cold", start_without_voice)
    D.chime = D.thinking = lambda: None
    daemon = D.VoiceDaemon()
    check("voice latency p50 <= 1.2 s", lambda: latency(daemon))
    check("Hindi question gets an English reply", lambda: hindi_reply(daemon))
    check("barge-in: never by his own voice on speakers, by yours on headphones",
          lambda: barge_in(daemon))
    check("ZONOS fails over to Piper", lambda: (True, "Piper is the primary voice (PRD change #24)"),
          counted=False)
    check('"Shut down, Alfred" stops every process in < 1.5 s', kill_under_1_5s)
finally:
    subprocess.run(PS + [str(ROOT / "scripts" / "stop_alfred.ps1")], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if _facts_before is None:
        FACTS.unlink(missing_ok=True)
    else:
        FACTS.write_bytes(_facts_before)

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
