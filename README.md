# Alfred · MK II

**A local-first personal AI assistant for Windows.** Alfred listens for "Wake up, Alfred", talks
back, runs your PC, teaches with spaced revision, reads your mail and calendar, and shows it all on a live sci-fi HUD wallpaper with a 3D reactor core.
The brain runs on your own GPU: no subscription, and your data stays on your machine.

Created by **Ansuman11055**.

## What Alfred does

- **Voice:** wake phrase or double clap, natural conversation, interrupt by voice (headset) or
  clap (speakers), "stop", "stand down", "shut down, Alfred". Voice ID: only your voice wakes him
  and approves actions.
- **Safe by design:** every action goes through a permission gateway with trust levels L0–L3. Risky
  actions ask first; deletions go to the Recycle Bin and are shown in Explorer before asking. An
  audit log records everything.
- **PC control:** open apps, make, move and delete folders, find files, windows, volume,
  brightness, dictation into any app, "look at my screen".
- **Study:** Socratic tutor with a HUD whiteboard, revision cards with spaced repetition, quizzes,
  an answer checker.
- **Day to day:** morning brief and evening review, reminders and routines, Gmail and Google
  Calendar, weather, web search and deep research, background tasks that announce themselves,
  30-minute check-ins.
- **Memory you control:** "what do you know about me", "forget that…", "what did I ask yesterday".
- **HUD MK II:** live wallpaper with system, brain, tasks, agents, activity, schedule, weather,
  reminders and approvals around a 3D reactor core that reacts to Alfred's voice. "Show me the
  earth" opens a 3D globe with live weather and earthquakes; "close it" hides it.
- **Gestures and face ID:** "gesture mode" turns on the camera (a small preview shows what it
  sees); a thumbs-up approves opening apps and YouTube, but only when it is your face.

## Requirements

- Windows 11 (64-bit)
- NVIDIA GPU with 8 GB VRAM or more (tested on an RTX 5050 laptop GPU)
- 16 GB RAM, about 15 GB free disk
- A microphone (a headset is best) and speakers
- Optional: a webcam for gestures and face ID; a Google account for mail and calendar

## Install

1. Install [git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).
2. Get the code and its Python packages:
   ```powershell
   git clone https://github.com/Ansuman11055/Alfred.git
   cd Alfred
   uv sync
   ```
3. Get the language model: `ollama pull gemma4:e4b`
4. Create your vault (settings, memory and logs live in `%USERPROFILE%\.openjarvis`):
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\init_vault.ps1
   ```
5. Run setup. It asks your name, how Alfred should address you (sir, ma'am, your name...), what you
   do and what he should help with, your browser, your news topics and your city, records your
   voice for voice ID, and lists any model that is still missing and where to get it:
   ```powershell
   uv run python scripts\setup_alfred.py
   ```
   Run it again any time to change your answers. `--face` teaches him your face for gesture
   approvals; `--voice` records new voice clips.
6. Optional keys for better web search and cloud help, all free tiers: copy `.env.example` to
   `.env` and fill in what you have, or set them as user environment variables.
7. Optional: Gmail and Google Calendar, see `docs/google_calendar_setup.md`.
8. Start Alfred: `powershell -ExecutionPolicy Bypass -File scripts\start_alfred.ps1`.
   To start him at every login: `scripts\install_autostart.ps1`.

Say **"Wake up, Alfred"**. After that, "Alfred" alone is enough.

## Uninstall

`scripts\uninstall_alfred.ps1` lists everything Alfred added to your PC (dry run). Add `-Remove` to
delete it all. Your own files in `AlfredWorkspace` are kept unless you add `-DeleteMyFiles`.

## Project layout

| Folder | What is in it |
|---|---|
| `core/` | agent, permission gateway, tools, server, config |
| `voice_daemon/` | wake, speech to text, text to speech, voice ID, approvals, check-ins |
| `hud/` | the wallpaper HUD: service, live telemetry, web page, 3D core |
| `shared/` | event bus, vault, reminders, cards, tasks |
| `scripts/` | start, stop, setup, autostart, uninstall, checks |
| `tests/` | `uv run pytest -q tests` |
| `docs/` | setup guides and the product documents |

## License

Proprietary. All rights reserved. See `LICENSE` and `THIRD_PARTY_NOTICES.md`.
