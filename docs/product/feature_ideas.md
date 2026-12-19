# Alfred: 40 features to add, ranked

Researched 2026-12-19.

**Where the ideas came from:**
- **Projects and products:** OpenClaw, Hermes Agent, Home Assistant Assist, Screenpipe, Google's Gemini agent / Scheduled Actions, ChatGPT Tasks, and open-source "Jarvis" builds.
- **What builders and users said:** Hacker News "Show HN" posts (Atticus, LocalGPT, Hitoku Draft), dev.to build write-ups, OpenAI and Google feature-request forums, a Sept 2026 user survey (Propeller Insights / EQUS, 1,034 adults), lecture-AI study tools, and 2026 "Build JARVIS" YouTube builds.
- **Not reachable:** Reddit blocks my tools, and Instagram needs a sign-in. Send me screenshots or reels from there and I'll add what they show.

Features Alfred already has are left out. Everything here stays within the ₹0 rule, stays local-first, and never acts without your OK.

## What people actually use and ask for (the evidence behind the ranking)
1. **Proactive check-ins** are the most-requested missing feature: many OpenAI and Google forum threads ask for it, and OpenClaw, LocalGPT and the Gemini agent all ship it as a "heartbeat".
2. **Dictation into any app:** one local-assistant builder called it "the feature I personally use most".
3. **Controlling the PC from the phone:** one Windows-assistant builder said it "became one of the most used features".
4. **Trust:** builders say people want to see what the assistant is about to do before it does it.
5. **Memory you control:** 79% of surveyed users want to own and control what the assistant remembers. Memory that is used only for them was the top choice (39%).
6. **Lecture → transcript → flashcards:** the leading study-app pattern in 2026.
7. **Speed and audio cues** decide whether people keep using voice.

## How the score is computed
**Score = Impact (1-5) × Fit (1-3) ÷ Effort (1 small, 2 medium, 3 large).**
- **Impact:** how much it improves daily use.
- **Fit:** how well it suits your work, studies and the Kyushu exchange.
- **Effort:** how big the build is.

The list is sorted by score. Group tells you what kind of feature it is.

| Rank | Feature | Group | What it does for you | Evidence | Impact | Fit | Effort | Score |
|---|---|---|---|---|---|---|---|---|
| 1 | **Dictation into any app** | Everyday | "Type this…" into Word, AutoCAD's command line, chat boxes | "feature I use most" (dev.to); isair/jarvis | 5 | 3 | 1 | **15** |
| 2 | **Recall past conversations** | Memory | "What did we decide about the footing last week?", with dates | Hermes session search; LocalGPT | 4 | 3 | 1 | **12** |
| 3 | **Memory viewer: "what do you know about me / forget that"** | Memory, trust | See, correct and delete what Alfred remembers, by voice or on the HUD | 79% want to own their data (survey) | 4 | 3 | 1 | **12** |
| 4 | **Evening review + plan tomorrow** | Proactive | What you did today, what's due tomorrow; puts study blocks on the Alfred calendar | Gemini daily summaries | 4 | 3 | 1 | **12** |
| 5 | **Exact engineering calculators** | Engineering | Section properties, IS 875 load combinations, bar weights, units: computed, not AI-guessed | builders: "limits belong in code" | 4 | 3 | 1 | **12** |
| 6 | **Answer checker** | Engineering, trust | A second free model checks numbers and units in engineering answers and flags mismatches | jarvis-ai verification layer | 4 | 3 | 1 | **12** |
| 7 | **Proactive check-ins (heartbeat)** | Proactive | Every 30 min on standby: important mail, class soon, cards due, task finished. Silent otherwise. | most-requested (forums); OpenClaw, LocalGPT, Gemini agent | 5 | 3 | 2 | **7.5** |
| 8 | **Background tasks + "tell me when done"** | Proactive | Long jobs run while you keep talking; HUD TASKS panel; announced when finished | Gemini Activity view, ChatGPT Tasks | 5 | 3 | 2 | **7.5** |
| 9 | **Lecture / meeting recorder** | Study | Local transcript, summary, formulas on the whiteboard, revision cards made for you | top 2026 study-app pattern (Lectures.AI etc.) | 5 | 3 | 2 | **7.5** |
| 10 | **"Show the plan first"** | Trust | For multi-step jobs, Alfred shows the steps on the HUD and you OK them all at once, not one by one | "people want to see what it's about to do" (dev.to) | 4 | 3 | 2 | **6** |
| 11 | **Study planner** | Study | Give exam dates, and Alfred spreads revision and card reviews on your calendar | ChatGPT Tasks | 4 | 3 | 2 | **6** |
| 12 | **Learned skills** | Agent | Save a multi-step job that worked as a named skill and rerun it on request | Hermes, OpenClaw skills | 4 | 3 | 2 | **6** |
| 13 | **Japanese helper (Kyushu)** | Study, travel | Translate signs, menus and emails; phrase practice as cards; "how do I say…" | Gemini Live, Astra | 4 | 3 | 2 | **6** |
| 14 | **Step-by-step calc sheet** | Engineering | IS 456 beam/slab/footing design printed as a hand-calc PDF with clause refs | engineering AI tools | 4 | 3 | 2 | **6** |
| 15 | **Phone notifications (ntfy)** | Phone | "Task done", "approval needed" pushed to your phone, free | OpenClaw channels; dev.to "most used" | 4 | 3 | 2 | **6** |
| 16 | **Clipboard actions** | Everyday | "Summarise / translate what I copied", "make a card from it" | desktop assistants | 3 | 2 | 1 | **6** |
| 17 | **People memory** | Memory | "Tanaka-sensei's office hours are Thursday 3 pm"; reminders tied to people | OpenClaw USER/MEMORY | 3 | 2 | 1 | **6** |
| 18 | **Media control** | Everyday | "Pause", "next song", "play lo-fi" | most Jarvis builds | 3 | 2 | 1 | **6** |
| 19 | **Modes: tutor / quiet / focus** | Everyday | Quiet = HUD text only; focus = no check-ins | many assistants | 3 | 2 | 1 | **6** |
| 20 | **Website watcher** | Proactive | "Tell me when the Kyushu results / IS amendment page changes" | HN commenter's daily use | 3 | 2 | 1 | **6** |
| 21 | **Weekly engineering digest** | Proactive | Sunday: IS amendments, Bentley/Autodesk news, your field | Gemini scheduled actions | 3 | 2 | 1 | **6** |
| 22 | **Phone → PC tasks (FR-21)** | Phone | Send Alfred tasks from your phone, get progress back | "one of the most used features" (dev.to) | 5 | 3 | 3 | **5** |
| 23 | **IS 456 drawing checker** | Engineering | Cover, spacing, min/max steel and lap checks on a DXF or schedule, with clauses | Bentley/Solibri-style checks | 5 | 3 | 3 | **5** |
| 24 | **STAAD design loop** | Engineering | Iterate sections until deflection and strength pass; report the lightest | Bentley's Claude + STAAD demo | 5 | 3 | 3 | **5** |
| 25 | **Whole-PDF Q&A with page numbers** | Study | "Summarise chapter 4", "which page covers torsion?" | Doc-QA tools, ReMindAI | 4 | 2 | 2 | **4** |
| 26 | **Habit / study stats** | Study | Focus sessions, cards done, study hours per week on the HUD | productivity assistants | 2 | 2 | 1 | **4** |
| 27 | **Expense tracker (₹ and ¥)** | Everyday | "Spent 1,200 yen on lunch": weekly totals in both currencies | skills hubs | 2 | 2 | 1 | **4** |
| 28 | **Offline Wikipedia** | Everyday | Answers from a local copy when the internet is down | Kiwix setups | 2 | 2 | 1 | **4** |
| 29 | **Screen-aware answers** | Agent | Alfred quietly knows which app and file you're in ("this drawing" just works) | Hitoku Draft, Atticus | 4 | 2 | 2 | **4** |
| 30 | **Run Python for calculations** | Engineering | Writes and runs a small calc in a locked sandbox, shows working | coding assistants | 3 | 2 | 2 | **3** |
| 31 | **3D frame viewer on the HUD** | Engineering | Rotate/zoom the STAAD frame, members coloured by stress | bertrandmbanwi Three.js HUD | 3 | 2 | 2 | **3** |
| 32 | **Travel helper** | Travel | Flight status, Fukuoka weather, trains, packing list | Gemini agent errands | 3 | 2 | 2 | **3** |
| 33 | **Click buttons in apps by voice** | Agent | Reads an app's controls and clicks ("press Analyse in STAAD"); always asks | JARVIS-VORNEX | 4 | 2 | 3 | **2.7** |
| 34 | **Multi-agent big jobs** | Agent | Split a big request across free cloud models, check, merge | PersonalJarvis | 4 | 2 | 3 | **2.7** |
| 35 | **Screen memory (opt-in)** | Memory | Saves the active window's text every few minutes; "what error did I see this morning?" | Screenpipe, Rewind, Recall | 3 | 2 | 3 | **2** |
| 36 | **Camera "what is this?"** | Vision | Point the webcam at a bolt or rebar tag and ask | Gemini Live, Astra | 3 | 1 | 2 | **1.5** |
| 37 | **Gesture control (FR-10)** | Vision | Open palm = stop, peace = HUD mode (on hold) | Home Assistant, LOCAL-JARVIS | 2 | 1 | 2 | **1** |
| 38 | **Smart home** | Home | Lights and fans via Home Assistant, if you get devices | Home Assistant Assist | 2 | 1 | 2 | **1** |
| 39 | **Browser automation** | Agent | Fill forms and click through sites; risky; always asks | bertrandmbanwi/Jarvis | 3 | 1 | 3 | **1** |
| 40 | **Natural back-and-forth voice** | Voice | Talk over each other with no pauses (speech-to-speech model) | Hermes full-duplex | 3 | 1 | 3 | **1** |

## Suggested build order
- **Batch 1: BUILT 2026-12-19 (PRD #61).** 1 dictation, 2 recall, 3 memory viewer, 4 evening review, 5 calculators, 6 answer checker.
- **Batch 2: BUILT 2026-12-19 (PRD #62).** 7 check-ins, 8 background tasks, 10 plan preview. *(15 phone notifications: on hold until you say so.)*
- **Batch 3, study and Kyushu:** 9 lecture recorder, 11 study planner, 13 Japanese helper, 14 calc sheets.
- **Batch 4, big engineering builds:** 23 drawing checker, 24 STAAD design loop, 22 phone → PC tasks.

Tell Claude the ranks or batch you want.

## Sources
- Builders and users:
  - dev.to: https://dev.to/ribuuai/i-built-a-voice-assistant-that-actually-controls-windows-lessons-from-building-a-desktop-ai-agent-4666, https://dev.to/lujianfu2008/i-built-a-fully-local-voice-ai-assistant-with-a-3d-avatar-heres-what-i-learned-3ojj, https://dev.to/abhishekbarali/how-i-made-a-local-voice-assistant-feel-instant-1o0p
  - Show HN: https://news.ycombinator.com/item?id=46930391 (LocalGPT), https://news.ycombinator.com/item?id=50049588 (Atticus), https://news.ycombinator.com/item?id=48402082 (Hitoku Draft)
  - OpenAI forum requests: https://community.openai.com/t/feature-request-proactive-time-aware-chats/1383384, https://community.openai.com/t/feature-request-proactive-personalized-voice-notifications-for-chatgpt/1418568
  - Survey: https://finance.yahoo.com/technology/ai/articles/ai-confessional-people-tell-ai-130000031.html
- Products:
  - OpenClaw: https://openclaw.ai, https://techradar.com/pro/what-is-openclaw
  - Hermes: https://hermes-agent.nousresearch.com/docs
  - Home Assistant: https://www.home-assistant.io/blog/2025/09/11/ai-in-home-assistant
  - Screenpipe: https://screenpi.pe/rewind
  - Gemini: https://blog.google/technology/google-deepmind/gemini-universal-ai-assistant/, https://www.techradar.com/computing/artificial-intelligence/geminis-new-scheduled-actions-feature-puts-catching-up-with-chatgpt-on-its-dayplanner
- Open-source builds: https://github.com/amanimran786/jarvis-ai, https://github.com/tbckdev/PersonalJarvis, https://github.com/bertrandmbanwi/Jarvis, https://ai-tldr.dev/tools/isair-jarvis/
- Study tools: https://apps.apple.com/app/lectures-ai/id6757114709, https://scrimba.com/articles/best-ai-study-tools-2026/
- Engineering: https://www.bentley.com/en/blog/ai-in-structural-engineering-workflows/
