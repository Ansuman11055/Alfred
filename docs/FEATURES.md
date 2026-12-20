# Alfred MK II: everything he can do

## 1. Voice and conversation
- **Wake:** "Wake up, Alfred" once after start-up; after that "Alfred" alone. A double clap also wakes him. "Alfred, open YouTube" in one breath goes straight to the request.
- **Voice ID:** only your voice wakes him and approves actions. It keeps a voice print per recording, so it works on the headset and the laptop mic. `setup_alfred.py --voice` records more clips.
- **Natural talk-back:** local Piper voice (custom-trained), streamed sentence by sentence. Lines never overlap.
- **Fast replies:** speech-to-text starts during your pause. Time, date, "how are you" and "are you there" are answered instantly, with no trip to the AI brain.
- **Interrupting him:** by voice (headset) or a double clap (speakers). "Stop" cancels the current task and refuses any pending approval.
- **Half-questions:** a pause mid-sentence is joined into one question if you continue within 2.5 s.
- **Standby:** "Stand down" / "stand by" / "standby" / "go to sleep" put him on standby. He also goes to standby after 6 s of silence.
- **Shut down:** "Shut down, Alfred" closes everything and restores your wallpaper. Ctrl+Alt+Shift+K does the same.
- **Away summary:** woken after 30+ minutes, he tells you what happened meanwhile.
- **Languages:** understands English, Hindi and Hinglish; replies in English.
- **Dictation:** "Type: …" types the words into the active app. Refuses inside terminals.
- **Media:** "pause", "play", "next song", "previous track".
- **Focus and quiet modes:** "focus mode" or "do not disturb" means no check-ins for an hour; "quiet mode" writes replies on the HUD instead of speaking them; "normal mode" ends both.

## 2. Safety and control
- **Permission gateway:** every action is checked against trust levels L0–L3, with default deny.
- **Approvals:** risky actions ask first, by voice ("approve" / "deny") or the web chat. An action you refused isn't asked again in the same request.
- **Closing windows:** always asks first, and names the real window ("close YouTube - Brave?").
- **Deleting:** opens the item in Explorer first, then asks. It goes to the Recycle Bin only and refuses paths that don't exist.
- **Honesty guard:** stops him claiming he did something no tool did; he admits it instead.
- **Audit log** of every decision, and a prompt-injection scan on web content.
- **Kill switch** by voice or hotkey.
- **Uninstaller:** dry run first, removes everything Alfred added, keeps your own files.

## 3. PC control
- **Apps:** open Brave (your browser), Chrome and VS Code. Asks the first time per session.
- **Windows:** list, focus, snap left/right, maximise, minimise, close. **Close just the current tab.**
- **Files and folders:** make, move and delete folders and files; find files by name or content (indexed, including PDFs); read excerpts.
- **System:** volume, brightness, battery and system status. Low-battery warnings.
- **Screen:** "look at my screen" describes the window (asks first; a red EYE shows on the HUD).
- **Performance mode:** "performance mode" / "game mode" / "I need the PC" switches off the HUD and frees the GPU; "normal mode" brings them back.

## 4. Gestures, face ID and the Earth view
- **Gesture mode:** "gesture mode" turns the camera on (only then); a small preview at the top right shows what it sees.
- **Thumbs-up approvals** for opening apps and YouTube, only when face ID sees your face.
- **Earth view:** "show me the earth" opens a 3D globe with satellite view, local weather and recent earthquakes; grab and turn it with your hands.

## 5. Study and tutoring
- **Socratic tutor:** asks what you know first; formulas appear on the HUD whiteboard.
- **Revision cards** with spaced repetition: save a card, "quiz me" and answer checking. Cards due show on the HUD.
- **Answer checker:** a second, cloud model checks an answer (asks first).
- **Save as PDF** of explanations and research.
- **Lecture recorder:** "Alfred, record this lecture" … "stop recording". Afterwards, in the background: a transcript, a summary with the key formulas (shown on the HUD), and 5 revision cards, saved in AlfredWorkspace\Lectures. Everything runs on your PC.

## 6. Search, research and cloud
- **Web search:** You.com, then Tavily, then DuckDuckGo. A Google results tab opens in Brave so you can see what he searched.
- **Deep research** with sources (asks first and names the cost).
- **Read a web page; download documents** such as manuals and datasheets.
- **Ask a cloud model:** Gemini, Groq or OpenRouter, free tiers, and only after asking.

## 7. Day to day
- **Gmail:** new and important mail, search, read.
- **Google Calendar:** today's events; adds events to the Alfred calendar (asks first).
- **Reminders:** spoken reminders, listing and cancelling.
- **Routines:** morning brief (weather, calendar, headlines, cards, mail) and the 9 pm evening review.
- **Weather** for any place, using your city by default.
- **Background tasks:** "…and tell me when it's done". He announces the result and asks any approvals from standby.
- **Check-ins** every 30 minutes (quiet from 11 pm to 7 am): important mail, upcoming events, cards due.
- **Plans:** requests with several steps show a STEPS board on the HUD.

## 8. Memory
- Remembers facts about you; "what do you know about me"; "forget that…".
- "What did I ask yesterday about…": recall from past conversations.

## 9. HUD MK II (live wallpaper)
- **3D reactor core:** copper coils, metal housing, bloom glow. It pulses with his voice and changes colour with his state.
- **Panels:** system (GPU, VRAM, RAM, battery, GPU history), brain, revision, tasks, agents, live activity, today's timeline, weather, reminders, approvals.
- **Status around the core:** voice and link readouts beside it, a voice waveform under it, and a greeting and clock.
- **Hologram overlay** for the Earth view, the whiteboard and plans.
- **Efficient:** stops drawing when a full-screen app covers it. 120 fps, quality settings, kiosk window (no title bar or taskbar icon), offline 3D library.

## 10. Product and setup
- **Install:** Windows 11 with an NVIDIA GPU; one-line install steps; `setup_alfred.py` asks your name, how Alfred addresses you, what you do, your browser, voice, news topics and city, then records voice ID and checks the models.
- **Per-user settings** in the vault: name, address word, location, browser, voice, news, trust level. No personal data in the code.
- **Autostart** at login and after sleep; restart always comes back in normal mode.
- **Low memory:** about 2 GB in use and 2.9 GB reserved.
- **Tests:** 228 automated tests. Proprietary licence, third-party notices.
