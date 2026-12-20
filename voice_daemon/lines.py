"""Alfred's own spoken lines (the ones the voice daemon says without the LLM), with a few ways
to say each so he does not repeat himself. Calm, dry, "sir" sparingly (PRD FR-12)."""
import random

LINES = {
    "online": ["Alfred online, sir.", "At your service, sir.", "Systems are up. Good to see you, sir.",
               "All systems running, sir.", "Back online. What's first, sir?", "Ready when you are, sir.",
               "Good to be back, sir.", "Online and listening, sir."],
    "shutdown": ["Shutting down, sir.", "Powering down. Good night, sir.", "Very well. Shutting down.",
                 "Shutting down. Call me when you need me, sir.", "Going dark, sir.", "Signing off, sir."],
    "lecture_on": ["Recording the lecture, sir. Say stop recording when it's over.",
                   "I'm recording, sir. Tell me when the class is over.",
                   "Recording started. I'll make notes once it's done, sir."],
    "lecture_off": ["Recording stopped, sir. I'll have your notes and revision cards ready shortly.",
                    "That's the lecture saved, sir. Notes and cards are on their way.",
                    "Stopped recording. I'll let you know when the notes are ready, sir."],
    "focus_on": ["Focus mode, sir. No check-ins for an hour; reminders still come through. Say normal mode to end it.",
                 "Focus mode on, sir. I'll keep quiet for an hour, reminders aside. Normal mode ends it.",
                 "I'll leave you to it, sir. An hour of quiet, reminders excepted. Say normal mode when you're done."],
    "quiet_on": ["Quiet mode, sir. My replies will be on the HUD.", "Going quiet, sir. Look to the HUD for my replies.",
                 "Understood. I'll write instead of speak, sir."],
    "perf_on": ["Performance mode, sir. The HUD is off and the GPU is yours. Say normal mode to bring it back.",
                "Performance mode. I've cleared the GPU for you, sir. Normal mode brings me back.",
                "Stepping aside, sir. The machine is all yours until you say normal mode."],
    "perf_off": ["Back to normal, sir.", "Normal mode, sir. The HUD is back.", "Everything's back, sir.",
                 "Normal service resumed, sir."],
    "earth_on": ["The Earth, sir.", "Here it is, sir.", "The globe is up, sir.", "There you are, sir. The world."],
    "gestures_on": ["Gesture mode, sir. The camera's on until you say gestures off.", "Watching for your hands, sir."],
    "gestures_off": ["Camera off, sir.", "Gestures off, sir."],
    "gesture_voice_only": ["That one needs your voice, sir. Say approve or deny.",
                           "For that, I need to hear it from you, sir. Approve or deny?"],
    "face_none": ["I couldn't see your face, sir, so I've denied it.", "No face in view, sir. Denied, to be safe."],
    "face_many": ["There's more than one face in view, sir, so I've denied it.", "Too many faces, sir. Denied, to be safe."],
    "face_other": ["I didn't recognise your face, sir, so I've denied it. Approve by voice, or run face setup again if you've changed your look.",
                   "That face didn't match, sir. Denied. If it was you with a new look, face setup will update me."],
    "holo_closed": ["Closed, sir.", "Hologram closed.", "Done, sir.", "Put away, sir.", "Hologram off."],
    "stand_down": ["Very good, sir.", "Standing down.", "As you wish, sir.", "I'll be here, sir.",
                   "Standing by, sir.", "Call me if you need me, sir.", "Of course. I'll be listening for my name."],
    "no_typing": ["I won't type into a terminal, sir.", "Not into a command window, sir.",
                  "That's a terminal, sir. I'd rather not type commands into it."],
    "on_it": ["On it, sir. I'll tell you when it's done.", "Very good, sir. I'll let you know when it's ready.",
              "Leave it with me, sir.", "I'll handle it in the background, sir.",
              "Working on it, sir. Carry on, I'll report back.", "Right away. I'll tell you when it's finished, sir."],
    "task_done": ["Sir, your task is done: {task}. {result}", "Sir, I've finished {task}. {result}",
                  "That's done, sir: {task}. {result}", "Finished, sir. {task}: {result}"],
    "task_failed": ["Sir, I couldn't finish {task}. {result}", "I'm afraid {task} didn't work out, sir. {result}",
                    "Sir, {task} ran into trouble. {result}"],
    "stopped": ["Stopped, sir.", "Very well, sir, I have stopped.", "Of course, sir.", "Stopping.",
                "Leaving it there, sir.", "Consider it dropped, sir."],
    "approved": ["Very good, sir.", "Right away.", "Consider it done, sir.", "On it.", "Certainly, sir.",
                 "Doing it now, sir.", "Very well."],
    "denied": ["As you wish, sir. I won't.", "Understood. Leaving it alone.", "Very well, I'll hold off.",
               "Cancelled, sir.", "Fair enough, sir. I'll leave it.", "No problem. Not doing it."],
    "voice_unsure": ["I couldn't confirm that was your voice, sir. Say it once more.",
                     "That didn't sound like you to me, sir. Once more, please.",
                     "I need to hear it from you, sir. Say it again, please."],
    "approve_again": ["Please say approve or deny.", "I need a clear approve or deny, sir.",
                      "Sorry, sir, was that approve or deny?", "I didn't catch that. Approve, or deny?"],
    "reminder": ["Reminder, sir: {text}", "A reminder for you, sir: {text}", "You asked me to remind you: {text}",
                 "Sir, it's time: {text}", "Just a nudge, sir: {text}"],
    "late_reminder": ["Earlier reminder, sir: {text}", "While you were away, this came due: {text}",
                      "This one came due while you were out, sir: {text}"],
    "battery": ["Battery at {percent} percent, sir, and not charging.",
                "Sir, the battery is down to {percent} percent. You may want the charger.",
                "We're at {percent} percent battery, sir. The charger would be wise.",
                "Battery's at {percent} percent, sir. I'd plug in soon."],
    "no_brain": ["I'm afraid my reasoning core isn't answering, sir.",
                 "My reasoning core is not responding. Give me a moment, sir.",
                 "My thinking's not coming through, sir. Try me again in a moment.",
                 "Something's wrong with my reasoning core, sir. One moment."],
    "how_are_you": ["All systems running smoothly, sir. How can I help?", "Very well, thank you, sir. And you?",
                    "Running nicely, sir. What can I do for you?", "In fine form, sir. What do you need?",
                    "Never better, sir. Busy day?"],
    "are_you_there": ["Always, sir.", "Right here, sir.", "I'm here, sir.", "Listening, sir.",
                      "Present and correct, sir."],
}
_recent: dict[str, list[str]] = {}


def say(name: str, **fields) -> str:
    """One of the ways to say `name`, never one of the last few he used."""
    used = _recent.setdefault(name, [])
    options = [o for o in LINES[name] if o not in used] or LINES[name]
    line = random.choice(options)
    used.append(line)
    del used[:-max(1, len(LINES[name]) // 2)]  # remember half of them: no repeats, still random
    return line.format(**fields)
