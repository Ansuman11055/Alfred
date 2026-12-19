# Alfred full checklist

Tick each line as it works. If one fails, tell Claude the section and line; `%USERPROFILE%\.openjarvis\logs\voice.err.log` shows what Alfred heard.

## 1. Waking and talking
- [ ] After start-up, "Wake up, Alfred" wakes him (chime)
- [ ] After that, "Alfred" alone wakes him
- [ ] "Alfred, open Chrome" in one breath works without a separate wake
- [ ] A double clap wakes him
- [ ] Someone else saying "Wake up, Alfred" does NOT wake him (voice ID)
- [ ] He goes back to standby after about 6 s of silence
- [ ] He talks back on every answer (no silent replies)
- [ ] Talking over him (with a headset) stops him and he listens
- [ ] A question said in two halves with a short pause is answered as one
- [ ] "Stop" mid-task cancels it and refuses any pending approval
- [ ] "Stand down" sends him to standby
- [ ] "Shut down, Alfred" closes everything (HUD gone, wallpaper restored)
- [ ] Woken after 30+ min away, he sums up what happened meanwhile

## 2. Approvals and safety
- [ ] Risky actions ask first; "approve" by voice works
- [ ] "Deny" / "no" refuses, and he does not ask the same thing again
- [ ] Someone else saying "approve" is ignored
- [ ] He never says "done" when nothing was done

## 3. Apps, files and PC
- [ ] "Open Chrome" (asks the first time this session) / AutoCAD / the other allowed apps
- [ ] "Make a folder called Tiger on my desktop": asks, then creates it in the right place
- [ ] "Delete the Tiger folder": opens it in Explorer first, asks, sends it to the Recycle Bin
- [ ] Deleting something that does not exist: he says so instead of asking
- [ ] "Find my file named …" finds it
- [ ] "Set the volume to 30": no question asked
- [ ] Dictation: "Type: hello world" types into Notepad, and refuses inside a terminal
- [ ] "Look at my screen, what's this?": asks, red EYE on HUD, describes the window

## 4. AutoCAD
- [ ] "Draw a beam/plan with …" draws in AutoCAD
- [ ] A preview of the drawing shows on the HUD

## 5. Search and cloud
- [ ] "Search …": a Google tab opens, answer comes with sources, HUD shows the heading
- [ ] Search uses You.com (or Tavily), not DuckDuckGo (check the log)
- [ ] "Research thoroughly …": asks first and names the cost
- [ ] "Ask Gemini …": asks to send to the cloud, answers
- [ ] "Check my answer: …": asks first, a second model checks it
- [ ] "Make that a PDF" saves it in AlfredWorkspace\Documents

## 6. Mail, calendar, reminders
- [ ] "Any new mail?" reads newest unread senders and subjects
- [ ] "Put a site visit on my calendar for 9 am tomorrow, remind me 30 min before": asks, event appears
- [ ] "What's on my calendar today?"
- [ ] "Remind me in 2 minutes to stretch": spoken after 2 minutes
- [ ] "List my reminders"

## 7. Study
- [ ] "Teach me …": asks what you know first; formulas show on the whiteboard
- [ ] "Save a card: question? answer": HUD REVISION shows it
- [ ] "Quiz me": asks, waits, checks your answer
- [ ] "Moment of inertia of a 300 by 450 rectangle" / "weight of 8 bars of 16 mm" / "convert 25 kN to kgf": correct numbers

## 8. Memory
- [ ] "Remember that I prefer M25 concrete" then later "What do you know about me?" lists it
- [ ] "What did I ask you about shear yesterday?" recalls it
- [ ] "Forget that I prefer M25": asks, then it is gone from the list

## 9. On his own (no wake needed)
- [ ] Morning brief routine runs at its time
- [ ] 9 pm evening review: "How was my day" summary
- [ ] Every 30 min (not 11 pm to 7 am): check-in about important mail / due cards / soon events
- [ ] Low battery warning
- [ ] "Do X and tell me when it's done": he says "on it", is free meanwhile, announces when finished
- [ ] A background task needing approval asks from standby

## 10. HUD
- [ ] Every panel shows data: node, schedule, cards, pulse, agents, tasks, activity, weather, approvals, reminders
- [ ] A request with 2+ actions shows a STEPS board
- [ ] Nothing is cut off on screen; no leftover "Hey Jarvis" hint

## 11. Staying up
- [ ] Alfred is still answering after 1 hour of idle
- [ ] Still answering after the PC wakes from sleep
- [ ] Unplugging and re-plugging the headset: he switches mics and keeps listening

## 12. Uninstall (do last, only if you want to)
- [ ] `scripts\uninstall_alfred.ps1` removes everything it lists, NVIDIA files included
