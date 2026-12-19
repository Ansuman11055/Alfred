"""First-run setup for a new Alfred install. Safe to re-run.

    uv run python scripts/setup_alfred.py           (everything)
    uv run python scripts/setup_alfred.py --voice   (only record voice clips, e.g. on another mic)

1. Your city -> weather, morning brief, reminders and calendar use its location and time zone.
2. Ten recordings of "Wake up, Alfred" -> voice ID, so only your voice wakes him and approves actions.
3. A check of the models Alfred needs, with where to get any that are missing.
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
}


def ask(q: str, default: str = "") -> str:
    a = input(f"{q}{f' [{default}]' if default else ''}: ").strip()
    return a or default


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
        print("  Try again, e.g. 'Mandi, Himachal Pradesh' or 'Springfield, Illinois'.")
    path = VAULT / "alfred.toml"
    block = (f'[location]\nname = "{loc["name"]}"\nlatitude = {loc["latitude"]}\n'
             f'longitude = {loc["longitude"]}\ntimezone = "{loc["timezone"]}"\n')
    text = path.read_text(encoding="utf-8")  # settings() above made sure it exists
    path.write_text(re.sub(r"(?ms)^\[location\]\n.*?(?=^\[|\Z)", block + "\n", text, count=1), encoding="utf-8")
    print(f"  Saved to {path}")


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
    if "--voice" in sys.argv:  # only (re)record voice ID clips, e.g. on a new microphone
        record_voice()
        sys.exit()
    print("Alfred setup. Press Enter to keep the value in [brackets].\n")
    set_location()
    record_voice()
    check_models()
    print("\nDone. Start Alfred with scripts\\start_alfred.ps1.")
