"""Alfred's own spoken lines (the ones the voice daemon says without the LLM), with a few ways
to say each so he does not repeat himself. Calm, dry, "sir" sparingly (PRD FR-12)."""
import random

LINES = {
    "online": ["Alfred online, sir.", "At your service, sir.", "Systems are up. Good to see you, sir."],
    "shutdown": ["Shutting down, sir.", "Powering down. Good night, sir.", "Very well. Shutting down."],
    "perf_on": ["Performance mode, sir. The HUD is off and the GPU is yours. Say normal mode to bring it back."],
    "perf_off": ["Back to normal, sir.", "Normal mode, sir. The HUD is back."],
    "holo_closed": ["Closed, sir.", "Hologram closed.", "Done, sir."],
    "stand_down": ["Very good, sir.", "Standing down.", "As you wish, sir."],
    "no_typing": ["I won't type into a terminal, sir.", "Not into a command window, sir."],
    "on_it": ["On it, sir. I'll tell you when it's done.", "Very good, sir. I'll let you know when it's ready."],
    "task_done": ["Sir, your task is done: {task}. {result}", "Sir, I've finished {task}. {result}"],
    "task_failed": ["Sir, I couldn't finish {task}. {result}"],
    "stopped": ["Stopped, sir.", "Very well, sir, I have stopped.", "Of course, sir."],
    "approved": ["Very good, sir.", "Right away.", "Consider it done, sir."],
    "denied": ["As you wish, sir. I won't.", "Understood. Leaving it alone.", "Very well, I'll hold off."],
    "approve_again": ["Please say approve or deny.", "I need a clear approve or deny, sir."],
    "reminder": ["Reminder, sir: {text}", "A reminder for you, sir: {text}", "You asked me to remind you: {text}"],
    "late_reminder": ["Earlier reminder, sir: {text}", "While you were away, this came due: {text}"],
    "battery": ["Battery at {percent} percent, sir, and not charging.",
                "Sir, the battery is down to {percent} percent. You may want the charger."],
    "no_brain": ["I'm afraid my reasoning core isn't answering, sir.",
                 "My reasoning core is not responding. Give me a moment, sir."],
}
_last: dict[str, str] = {}


def say(name: str, **fields) -> str:
    """One of the ways to say `name`, never the same as last time."""
    options = [o for o in LINES[name] if o != _last.get(name)] or LINES[name]
    _last[name] = line = random.choice(options)
    return line.format(**fields)
