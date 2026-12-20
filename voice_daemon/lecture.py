"""Lecture recorder: "Alfred, record this lecture" ... "stop recording". The mic audio Alfred
already hears is saved to ~/AlfredWorkspace/Lectures/<date>.wav; afterwards a background
process (python -m voice_daemon.lecture <wav>) writes the transcript, a summary with the key
formulas and revision cards, and Alfred announces it like any background task.
Everything stays on this PC: Whisper and the local model do the work."""
import json
import logging
import re
import subprocess
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np

log = logging.getLogger("alfred.voice.lecture")
FOLDER = Path.home() / "AlfredWorkspace" / "Lectures"
MAX_S = 3 * 3600  # stops by itself after 3 hours
OLLAMA = "http://127.0.0.1:11434/api/chat"
CHUNK_WORDS = 2500  # the model reads a long lecture in parts

START = re.compile(r"\b(record|start recording)\b.{0,25}\b(lecture|class|lesson|meeting|this)\b", re.I)
STOP = re.compile(r"\bstop (the )?recording\b|\b(lecture|class) (is )?(over|finished|done)\b", re.I)


class Recorder:
    """Writes 16 kHz mono frames to a WAV file as they arrive."""

    def __init__(self, name: str | None = None) -> None:
        FOLDER.mkdir(parents=True, exist_ok=True)
        self.path = FOLDER / f"{name or datetime.now().strftime('Lecture %Y-%m-%d %H%M')}.wav"
        self.wav = wave.open(str(self.path), "wb")
        self.wav.setnchannels(1), self.wav.setsampwidth(2), self.wav.setframerate(16000)
        self.started = time.monotonic()

    def write(self, frame: np.ndarray) -> bool:
        """Add one frame; False once MAX_S is reached (the caller then stops)."""
        self.wav.writeframes(frame.astype(np.int16).tobytes())
        return time.monotonic() - self.started < MAX_S

    def stop(self) -> Path:
        self.wav.close()
        return self.path


def start_processing(wav: Path, model: str, task_id: str) -> None:
    """Transcribe and summarise in a separate low-priority process, so Alfred stays responsive."""
    subprocess.Popen([sys.executable, "-m", "voice_daemon.lecture", str(wav), model, task_id],
                     cwd=Path(__file__).resolve().parents[1], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW)


def ask(model: str, prompt: str, raw: bool = False) -> str:
    """The model's answer; LaTeX turned into plain symbols unless raw (JSON needs its braces)."""
    r = httpx.post(OLLAMA, timeout=600, json={"model": model, "stream": False,
                                               "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    text = r.json()["message"]["content"].strip()
    return text if raw else plain(text)


GREEK = {"tau": "τ", "sigma": "σ", "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "phi": "φ",
         "rho": "ρ", "epsilon": "ε", "lambda": "λ", "mu": "μ", "theta": "θ", "pi": "π", "Delta": "Δ"}
SYMBOLS = {"times": "×", "cdot": "·", "ge": "≥", "geq": "≥", "le": "≤", "leq": "≤", "neq": "≠",
           "approx": "≈", "sqrt": "√", "pm": "±", "infty": "∞"}


def plain(text: str) -> str:
    """LaTeX the model writes anyway ($\\tau_v \\ge 0.4$) -> plain Unicode (τv ≥ 0.4)."""
    text = re.sub(r"\\(?:text|mathrm|mathbf)\{([^}]*)\}", r"\1", text)
    text = re.sub(r"\\frac\{([^}]*)\}\{([^}]*)\}", r"(\1)/(\2)", text)
    text = re.sub(r"\\([A-Za-z]+)", lambda m: GREEK.get(m.group(1)) or SYMBOLS.get(m.group(1)) or m.group(1), text)
    text = re.sub(r"_\{([^}]*)\}|_(\w)", lambda m: m.group(1) or m.group(2), text)
    return re.sub(r"[ \t]{2,}", " ", text.replace("$", "").replace("{", "").replace("}", ""))


def chunks(text: str) -> list[str]:
    words = text.split()
    return [" ".join(words[i:i + CHUNK_WORDS]) for i in range(0, len(words), CHUNK_WORDS)] or [""]


def cards_from(answer: str) -> list[dict]:
    """The JSON list of {"q", "a"} in the model's answer (it sometimes wraps it in prose)."""
    m = re.search(r"\[.*\]", answer, re.S)
    try:
        items = json.loads(m.group(0)) if m else []
    except ValueError:
        return []
    return [i for i in items if isinstance(i, dict) and i.get("q") and i.get("a")][:8]


def load_audio(path: Path) -> np.ndarray:
    """16 kHz mono float32 from Alfred's own WAV recordings or any downloaded audio (m4a, webm,
    mp3...). Decoded with PyAV directly: faster-whisper's own file reader fails with PyAV 19."""
    if path.suffix == ".wav":
        with wave.open(str(path)) as w:
            return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    import av
    out = []
    with av.open(str(path)) as c:
        rs = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in c.decode(audio=0):
            out += [o.to_ndarray().reshape(-1) for o in rs.resample(frame)]
    return np.concatenate(out).astype(np.float32) / 32768


def stamp(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def process(wav: Path, model: str, kind: str = "university lecture") -> str:
    """Transcript, summary, formulas and cards for one recording or downloaded video/podcast
    audio. Returns a one-line result."""
    import voice_daemon.stt  # noqa: F401  CUDA DLL folders
    from faster_whisper import WhisperModel

    from shared import cards
    audio = load_audio(wav)
    whisper = WhisperModel("large-v3-turbo", device="cuda", compute_type="int8_float16")
    segs, _ = whisper.transcribe(audio, vad_filter=True, beam_size=1, condition_on_previous_text=False)
    segs = list(segs)
    transcript = " ".join(s.text.strip() for s in segs).strip()
    del whisper
    wav.with_suffix(".txt").write_text("\n".join(f"[{stamp(s.start)}] {s.text.strip()}" for s in segs), encoding="utf-8")
    if len(transcript.split()) < 30:
        return f"the recording {wav.stem} had almost no speech in it"
    chapters = ""
    if "lecture" not in kind:  # videos and podcasts: chapters with timestamps
        timed = "\n".join(f"[{stamp(s.start)}] {s.text.strip()}" for s in segs[::max(1, len(segs) // 300)])
        chapters = plain(ask(model, "Here is a timestamped transcript (every few lines). Write 4 to 10 chapters as "
                                    "lines 'm:ss Title' using the real timestamps, nothing else:\n\n" + timed))
    notes = [ask(model, f"These are notes from part of a {kind}. "
                        "Summarise the main points in 5 short bullet points and list every formula exactly, "
                        "in plain Unicode (no LaTeX):\n\n" + part) for part in chunks(transcript)]
    summary = ask(model, "Combine these notes into: a title (one line), a summary of at most 8 bullet "
                         "points, and a 'Formulas' list. Plain text and plain Unicode symbols (τ, ×, ≥), no LaTeX, no $.\n\n"
                         + "\n\n".join(notes))
    made = cards_from(ask(model, "From these notes, write 5 revision questions with short answers as a "
                                 'JSON list like [{"q": "...", "a": "..."}]. Only the JSON.\n\n' + summary, raw=True))
    first = summary.splitlines()[0].lstrip("# ").strip()
    title = (first if len(first) <= 60 else first[:60].rsplit(" ", 1)[0]) or wav.stem  # cut at a word
    for c in made:
        cards.add(title, c["q"], c["a"])
    wav.with_suffix(".md").write_text(f"{summary}\n\n" + (f"## Chapters\n{chapters}\n\n" if chapters else "") + "## Revision cards\n" +
                                      "".join(f"- {c['q']} — {c['a']}\n" for c in made), encoding="utf-8")
    try:  # the key formulas on the HUD whiteboard
        from core.tools import whiteboard
        formulas = [line.strip("-•* ") for line in summary.split("Formulas", 1)[-1].splitlines() if line.strip("-•* ")]
        formulas = [f for f in formulas if not re.match(r"(none|no formulas|n/?a)\b", f, re.I)]
        if formulas:  # nothing to show for a video without maths
            whiteboard.show(title.upper(), formulas[:8])
    except Exception:  # noqa: BLE001 - the HUD is a bonus
        pass
    return (f"{title}: notes saved in Lectures as {wav.with_suffix('.md').name}, "
            f"{len(made)} revision cards added")


def download_audio(url: str) -> tuple[Path, str]:
    """The audio track of a video or podcast link (any site yt-dlp supports) into Lectures."""
    import yt_dlp
    FOLDER.mkdir(parents=True, exist_ok=True)
    opts = {"format": "bestaudio/best", "outtmpl": str(FOLDER / "%(title).80B [%(id)s].%(ext)s"),
            "noplaylist": True, "quiet": True, "no_warnings": True, "max_filesize": 600 * 1024 * 1024}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=True)
        return Path(y.prepare_filename(info)), info.get("title") or "video"


def start_url(url: str, model: str, task_id: str) -> None:
    """Notes from a video or podcast link in a low-priority background process."""
    subprocess.Popen([sys.executable, "-m", "voice_daemon.lecture", "--url", url, model, task_id],
                     cwd=Path(__file__).resolve().parents[1], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    from shared import tasks
    if sys.argv[1] == "--url":
        url, model_name, tid = sys.argv[2], sys.argv[3], sys.argv[4]
        try:
            audio_file, title = download_audio(url)
            tasks.finish(tid, process(audio_file, model_name, f"video or podcast called '{title}'"))
        except Exception as exc:  # noqa: BLE001 - always tell the user how it ended
            tasks.finish(tid, f"failed ({type(exc).__name__}: {exc})"[:200], ok=False)
        sys.exit()
    path, model_name, tid = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    try:
        tasks.finish(tid, process(path, model_name))
    except Exception as exc:  # noqa: BLE001 - always tell the user how it ended
        tasks.finish(tid, f"processing failed ({type(exc).__name__}: {exc})"[:200], ok=False)
