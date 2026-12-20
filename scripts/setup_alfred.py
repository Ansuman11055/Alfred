"""First-run setup for a new Alfred install. Safe to re-run.

    uv run python scripts/setup_alfred.py           (everything)
    uv run python scripts/setup_alfred.py --voice   (only record voice clips, e.g. on another mic)
    uv run python scripts/setup_alfred.py --face    (learn your face for thumbs-up approvals)

1. About you -> your name, how Alfred addresses you, what you do and what you care about (USER.md),
   your browser and the news topics in the morning brief.
2. Your city -> weather, morning brief, reminders and calendar use its location and time zone.
3. Ten recordings of "Wake up, Alfred" -> voice ID, so only your voice wakes him and approves actions.
4. A check of the models Alfred needs, with where to get any that are missing.
Everything is written to your vault (%USERPROFILE%\\.openjarvis), never to the repo.
"""
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.vault import settings, vault_dir  # noqa: E402

VAULT = vault_dir()
MODELS = {  # what Alfred needs in the vault, and where it comes from
    "Speech voice (Piper)": (VAULT / "voices" / "piper", "*.onnx",
        "https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_GB/alan/medium  (the .onnx and .onnx.json)"),
    "Speaker model (voice ID)": (VAULT / "models" / "speaker", "wespeaker_en_voxceleb_resnet34_LM.onnx",
        "https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models"),
    "Gestures (optional)": (VAULT / "models" / "gesture", "gesture_recognizer.task",
        "https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/latest/gesture_recognizer.task"),
    "Face detection (optional)": (VAULT / "models" / "face", "face_detection_yunet_2023mar.onnx",
        "https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet"),
    "Face ID (optional)": (VAULT / "models" / "face", "face_recognition_sface_2021dec.onnx",
        "https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface"),
}


def ask(q: str, default: str = "") -> str:
    a = input(f"{q}{f' [{default}]' if default else ''}: ").strip()
    return a or default


def set_block(name: str, body: str) -> None:
    """Replace the [name] table of the vault's alfred.toml (settings() made sure it exists)."""
    path = VAULT / "alfred.toml"
    text = path.read_text(encoding="utf-8")
    block = f"[{name}]\n{body}\n\n"
    new, n = re.subn(rf"(?ms)^\[{name}\]\n.*?(?=^\[|\Z)", lambda _: block, text, count=1)
    path.write_text(new if n else text.rstrip() + "\n\n" + block, encoding="utf-8")


def q(text: str) -> str:
    """A TOML string value."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def feed(topic: str) -> str:
    from urllib.parse import quote_plus
    return (f"    {{ label = {q(topic.capitalize())}, url = "
            f"{q(f'https://news.google.com/rss/search?q={quote_plus(topic)}&hl=en&gl=US&ceid=US:en')} }},")


def about_you() -> None:
    s = settings()
    user = s.get("user", {})
    name = ask("Your first name", user.get("name", ""))
    word = ask("How should Alfred address you? (sir, ma'am, boss, or your name)", user.get("address") or "sir")
    set_block("user", f"name = {q(name)}\naddress = {q(word)}")
    browser = ask("Your browser: brave, chrome, or Enter for Windows' default",
                  s.get("apps", {}).get("browser", "").removesuffix(".exe"))
    set_block("apps", f"browser = {q(browser.lower() + '.exe' if browser else '')}")
    topics = [t.strip() for t in ask("News topics for the morning brief, separated by commas (e.g. "
                                     "technology, football)", "").split(",") if t.strip()]
    if topics:
        feeds = "\n".join([feed("world"), *(feed(t) for t in topics[:5])])
        set_block("brief", f"feeds = [\n{feeds}\n]\nper_feed = 3")
    md = VAULT / "USER.md"
    if md.exists() and not ask(f"{md.name} already describes you. Write it again? y/n", "n").lower().startswith("y"):
        return
    work = ask("What do you do? (e.g. 'second-year physics student', 'nurse', 'web developer')", "")
    likes = ask("What should Alfred help with most? (e.g. exams, coding, fitness, my small business)", "")
    lines = [f"{name or 'The user'}: {work}." if work else f"{name or 'The user'}."]
    if likes:
        lines.append(f"\nFocus (help actively, bring up related deadlines and resources):\n- {likes}")
    lines.append(f'\nAddress them as "{word}" now and then, never in every sentence.')
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"  Saved to {md} (edit it any time; Alfred reads it on every reply).")


def set_location() -> None:
    from core.tools.weather import locate
    current = settings()["location"]
    while True:
        city = ask("Your city (add the state or country if the name is common)", current["name"])
        try:
            loc = locate(city)
        except Exception as e:  # noqa: BLE001 - offline
            print(f"  Could not look it up ({e}). Check the internet connection and try again.")
            continue
        if loc and ask(f"  Found {loc['name']} ({loc['timezone']}). Use it? y/n", "y").lower().startswith("y"):
            break
        print("  Try again, e.g. 'Springfield, Illinois' or 'Perth, Australia'.")
    set_block("location", f'name = {q(loc["name"])}\nlatitude = {loc["latitude"]}\n'
                          f'longitude = {loc["longitude"]}\ntimezone = {q(loc["timezone"])}')
    print(f"  Saved to {VAULT / 'alfred.toml'}")


def record_voice() -> None:
    import numpy as np
    import sounddevice as sd
    out = VAULT / "voice_samples" / "positive"
    have = len(list(out.glob("*.wav"))) if out.exists() else 0
    if not ask(f"Record 10 clips of 'Wake up, Alfred' for voice ID ({have} saved)? y/n", "y" if have < 10 else "n").lower().startswith("y"):
        return
    out.mkdir(parents=True, exist_ok=True)
    for i in range(1, 11):
        input(f"  Clip {i}/10: press Enter, then say 'Wake up, Alfred' within 3 seconds...")
        audio = sd.rec(int(3 * 16000), samplerate=16000, channels=1, dtype="int16")
        sd.wait()
        if np.abs(audio).max() < 500:
            print("  That was silent; check the microphone. Skipped.")
            continue
        with wave.open(str(out / f"setup_{i:02d}.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(audio.tobytes())
    (VAULT / "models" / "speaker" / "me.npy").unlink(missing_ok=True)  # re-learned from the new clips
    print("  Saved. Alfred learns your voice from them the next time he starts.")


def check_models() -> None:
    print("\nModels:")
    for name, (folder, pattern, source) in MODELS.items():
        ok = folder.exists() and any(folder.glob(pattern))
        print(f"  {'OK     ' if ok else 'MISSING'} {name}" + ("" if ok else f"\n          put it in {folder}\n          from {source}"))
    model = re.search(r'^default_model\s*=\s*"([^"]+)"', (Path(__file__).resolve().parents[1] / "core" / "config" / "openjarvis.toml")
                      .read_text(encoding="utf-8"), re.M).group(1)
    have = subprocess.run(["ollama", "list"], capture_output=True, text=True).stdout if shutil.which("ollama") else ""
    print(f"  {'OK     ' if model in have else 'MISSING'} Language model {model}" +
          ("" if model in have else f"\n          install Ollama (https://ollama.com), then run: ollama pull {model}"))


if __name__ == "__main__":
    if "--face" in sys.argv:  # learn the face for gesture approvals
        from voice_daemon.vision import enroll
        input("Face ID: sit as you normally do, look at the screen, press Enter, then turn your head a little now and then...")
        n = enroll()
        print(f"  Saved {n} face prints." if n >= 10 else f"  Only {n} usable shots (need 10): better light, one face in view, and try again.")
        sys.exit()
    if "--voice" in sys.argv:  # only (re)record voice ID clips, e.g. on a new microphone
        record_voice()
        sys.exit()
    print("Alfred setup. Press Enter to keep the value in [brackets].\n")
    about_you()
    set_location()
    record_voice()
    check_models()
    print("\nDone. Start Alfred with scripts\\start_alfred.ps1.")
