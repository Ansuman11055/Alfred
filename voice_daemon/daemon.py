"""Alfred's voice loop: wake -> listen -> transcribe -> think -> speak, with barge-in and kill switch.

    uv run python -m voice_daemon.daemon

States: STANDBY (wake word / double clap only) -> LISTENING -> THINKING -> SPEAKING -> LISTENING
(follow-up window) -> STANDBY. Kill phrases are checked before the LLM ever sees the text.
shortcut: pause-based end of turn (no Smart Turn model), add it if Alfred cuts people off mid-thought.
"""
import json
import logging
import os
import queue
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
import time
import tomllib
from collections import deque
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import numpy as np
import sounddevice as sd
from openjarvis.tools.approval_store import STATUS_APPROVED, STATUS_DENIED, ApprovalStore
from openwakeword.model import Model as WakeModel
from openwakeword.vad import VAD
from psutil import NoSuchProcess, Process, sensors_battery

from shared import reminders, tasks
from shared.schemas.events import AssistantState, VoiceEvent
from shared.vault import performance_mode, vault_dir
from voice_daemon import checkin, schedule
from voice_daemon.approvals import decide, question
from voice_daemon.away import summary as away_summary
from voice_daemon.bus import BusClient
from voice_daemon.clap import ClapDetector
from voice_daemon.dictation import EXACT, cleanup, spoken_text, type_text
from voice_daemon.lines import say as phrase
from voice_daemon.stt import Transcriber
from voice_daemon import lecture, performance, quick
from voice_daemon.tts import Speaker, chime, thinking
from voice_daemon.voice_id import VoiceId

log = logging.getLogger("alfred.voice")

ROOT = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:8000/v1/chat/completions"
MODEL = tomllib.loads((ROOT / "core/config/openjarvis.toml").read_text(encoding="utf-8"))[
    "intelligence"]["default_model"]
SR, FRAME = 16000, 1280  # 80 ms frames, what openWakeWord expects
WAKE_COOLDOWN, KILL_THRESHOLD = 1.5, 0.6
# Optional custom kill model; without it the spoken kill phrase is matched in the transcript.
KILL_FILE = vault_dir() / "wakewords" / "shut_down_alfred.onnx"
SPEECH_P, END_SILENCE_S, NO_SPEECH_S, MAX_UTTER_S = 0.5, 0.7, 6.0, 30.0
EARLY_STT_S = 0.3  # transcribe after this much silence; used if the silence lasts END_SILENCE_S
MIC_STALL_S = 2.0  # no frames for this long = the mic went away
MIC_RETRY_S = 3.0
FOLLOW_UP_S = 20.0  # after Alfred speaks, listen for a reply without the wake word
AWAY_SUMMARY_S = 1800  # woken after 30+ min on standby: say what happened meanwhile (FR-12)
INDEX_EVERY_S = 1800  # refresh the file index (FR-18) this often, on standby
KEEP_CONVERSATION_S = 600  # a wake within 10 min of standby continues the same conversation
# Interrupt when 3 of the last 4 frames (~0.3 s) are the user: one dipping frame no longer resets
# it (16/16 simulated interruptions over speakers caught, none false; strict 4-in-a-row missed 1).
BARGE_HITS, BARGE_WINDOW = 3, 4
# "Wake up, Alfred" is matched in Whisper's transcript of short standby phrases: home-trained
# openWakeWord models caught only 2-3 of 6 of the user's takes at 4-7 false wakes/hour.
PHRASE_MIN_S, PHRASE_MAX_S, PHRASE_END_S = 0.4, 2.5, 0.5
BACKGROUND = re.compile(r"[\s,.]*\b(?:(?:and\s+)?(?:in the background|tell me when (?:it'?s|it is) (?:done|ready|finished)|"
                        r"let me know when (?:it'?s|it is) (?:done|ready|finished)|get back to me when (?:it'?s|it is) "
                        r"(?:done|ready|finished)))\b[\s,.!]*", re.IGNORECASE)
BG_NOTE = ("\n\n(Note from Alfred's system: this runs in the background. Do the whole job with your tools, "
           "then end with a 2-sentence summary of the result for Alfred to read out.)")
# On speakers his last words still ring in the room (and the output buffer) after say() returns;
# heard as speech they interrupted him and went to the brain as a request (2026-12-20 log).
ECHO_TAIL_S = 0.8
JOIN_S = 2.5  # speech this soon after a question was sent is its second half (a pause)
STOP = re.compile(r"^\W*(alfred\W*)?(stop|cancel|never\s*mind|forget\s*(it|that)|that'?s\s*enough|hold\s*on)\b",
                  re.IGNORECASE)
# "Close it" / "hide that view": only while the Earth view or the whiteboard is on the HUD.
GESTURE_MODE = re.compile(r"^\W*(alfred\W*)?(gesture mode|gestures)(\s+(on|off))?\W*$", re.IGNORECASE)
EARTH_SHOW = re.compile(r"^\W*(alfred\W*)?(please\W*)?(show( me)?|open|bring up|pull up|display)\s+(the\s+)?"
                        r"(earth|globe|world)(\s+view)?(\W*alfred)?\W*$", re.IGNORECASE)
HOLO_CLOSE = re.compile(r"^\W*(alfred\W*)?(please\W*)?(close|hide|dismiss|remove)\b.{0,30}$", re.IGNORECASE)
# Focus: no check-ins or chatter for an hour. Quiet: replies go on the HUD instead of being spoken.
# "Normal mode" ends both (and performance mode).
FOCUS_ON = re.compile(r"^\W*(alfred\W*)?(focus mode|(do not|don'?t) disturb( me)?)\b.{0,20}$", re.IGNORECASE)
QUIET_ON = re.compile(r"^\W*(alfred\W*)?(quiet|silent|text) mode\b.{0,20}$", re.IGNORECASE)
FOCUS_S = 3600
COMMAND_MAX_S = 8.0  # once woken: "Alfred, open Chrome" is heard whole on standby
NAME = re.compile(r"\bal\s*fred\w*\b", re.IGNORECASE)
# High-risk only because they open the browser or an app: a thumbs-up (with face ID) may approve
# these; deleting, closing windows, looking at the screen or sending text off the PC stay voice-only.
THUMBS_OK_HIGH = {"open_app", "play_youtube"}
# After "ready": the HUD fades the blue screen (0.6 s), brings in the panels (~2 s) and flares the
# reactor (~1 s in); the start-up line lands on that flare.
BOOT_LINE_DELAY_S = 3.4
WAKE_PHRASE = re.compile(r"\bwake\s*up\W*al\s*fred|\bal\s*fred\w*\W*wake\s*up\b", re.IGNORECASE)

# Either word order: "Shut down, Alfred" / "Alfred, shut down".
KILL = re.compile(r"\bshut\s*down[\s,]*alfred\b|\balfred[\s,]*shut\s*down\b", re.IGNORECASE)
# "Stand down" alone also counts, but only as the whole utterance.
# "Stand by" / "standby" / "go to sleep" too: the user says those as often as "stand down".
STAND_DOWN = re.compile(r"\bstand\s*(down|by)[\s,]*alfred\b|\balfred[\s,]*(stand\s*(down|by)|go to (sleep|standby))\b|"
                        r"^\W*(alfred\W*)?(stand\s*)?(down|by)\W*(alfred)?\W*$|^\W*(alfred\W*)?go to (sleep|standby)\W*(alfred)?\W*$",
                        re.IGNORECASE)
# The wake word's tail often lands in the utterance; with a pause after it, that is all Whisper hears.
WAKE_ECHO = re.compile(r"^\W*((hey|hi|okay|ok)?\W*jarvis|alfred\W*wake\s*up|wake\s*up\W*alfred)\W*", re.IGNORECASE)
CLAUSE_END = re.compile(r"(?<=[.?!;:])\s+")
MARKDOWN = re.compile(r"[*#`_>|]+")


def headphones_active() -> bool:
    """Voice barge-in while Alfred talks is only possible when the mic can't hear him."""
    name = sd.query_devices(kind="output")["name"].lower()
    return any(k in name for k in ("headphone", "headset", "hs ", "buds", "earphone"))


def stop_everything(goodbye=None) -> None:
    """Hard kill: every process start_alfred.ps1 recorded (and its children), then this one.
    Done here with psutil, not by launching stop_alfred.ps1: a console-less PowerShell exits
    without running the script, and a child of this process would die in its own kill."""
    pid_file = vault_dir() / "alfred_pids.json"
    me = Process()
    mine = {me.pid, *(p.pid for p in me.parents())}  # our uv parent exits when we do
    if pid_file.exists():
        for pid in json.loads(pid_file.read_text(encoding="utf-8")).values():
            if pid in mine:
                continue
            try:
                root = Process(pid)
                for p in [*root.children(recursive=True), root]:
                    p.kill()
            except NoSuchProcess:
                pass
        pid_file.unlink(missing_ok=True)
    try:  # the HUD drew the wallpaper: repaint the normal one
        from hud.wallpaper import refresh_wallpaper
        refresh_wallpaper()
    except Exception:
        log.exception("wallpaper refresh failed")
    if goodbye:
        goodbye()
    os._exit(0)


def earth_open() -> bool:
    """Is the Earth view on the HUD? (Reads its state file; no tool imports on every utterance.)"""
    try:
        return bool(json.loads((vault_dir() / "hud" / "earth.json").read_text(encoding="utf-8")).get("open"))
    except (OSError, ValueError):
        return False


def earth_reset() -> None:
    """Start with the Earth view closed: it only opens when the user asks."""
    path = vault_dir() / "hud" / "earth.json"
    try:
        s = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if s.get("open"):
        s["open"] = False
        path.write_text(json.dumps(s), encoding="utf-8")


def earth_command(text: str) -> str | None:
    """'Close it' / 'zoom in' / 'zoom out' while the Earth view is open; anything else goes on."""
    if HOLO_CLOSE.search(text):
        return "close"
    t = text.lower()
    if re.search(r"\bsatellite\b", t):
        return "satellite"
    if re.search(r"\b(globe|normal|hologram) view\b", t):
        return "globe"
    return "zoom_in" if re.search(r"\bzoom (in|closer)\b|\bcloser\b", t) else "zoom_out" if re.search(r"\bzoom (out|back)\b", t) else None


def hologram_open() -> bool:
    """Is the whiteboard on the HUD right now (it shows for viewer_seconds)?"""
    from hud.telemetry import board
    c = board()
    return c is not None and time.time() - c["mtime"] < 60


def first_sentences(text: str, n: int = 2) -> str:
    """The first n sentences, without Markdown, for reading a result out."""
    clean = MARKDOWN.sub("", text).replace("\n", " ")
    return " ".join(re.split(r"(?<=[.!?])\s+", clean.strip())[:n])


def after_name(text: str) -> str:
    """The request said together with the wake words ("Alfred, open Chrome" -> "open Chrome"),
    or "" when there is none worth sending (fewer than two words)."""
    parts = NAME.split(text, 1)
    before, after = (parts + [""])[:2]
    rest = after if after.strip(" ,.!?") else before
    rest = re.sub(r"\b(hey|wake\s*up|okay|ok)\b", " ", rest, flags=re.IGNORECASE).strip(" ,.!?")
    return rest if len(rest.split()) >= 2 else ""


class VoiceDaemon:
    gestures: "queue.Queue | None" = None  # set in __init__; None in tests that skip it
    peak_p = peak_level = 0.0  # loudest speech score and level while listening (for the log)
    recorder = None  # a lecture being recorded (voice_daemon/lecture.py)
    focus_until = 0.0  # time.time() until which check-ins and chatter wait
    quiet = False  # replies on the HUD instead of out loud
    quiet_lines: list[str] = []
    early = None  # one worker that transcribes during the end-of-speech silence
    spec = None  # that early transcript (a Future), dropped if the user speaks again
    def __init__(self) -> None:
        started = Process().create_time()  # start-up timing, logged per stage
        lap = lambda what: log.info("start-up: %s at %.1f s", what, time.time() - started)
        lap("imports done")
        self.bus = BusClient()
        self.boot("loading wake word", 0.25)
        # "Hey Jarvis" was dropped at the user's request; openWakeWord only runs a custom kill model.
        self.wake = (WakeModel(wakeword_models=[str(KILL_FILE)], inference_framework="onnx")
                     if KILL_FILE.exists() else None)
        self.kill_key = KILL_FILE.stem if KILL_FILE.exists() else None
        self.vad, self.clap = VAD(), ClapDetector()
        lap("wake word and VAD loaded")
        self.boot("loading speech recognition", 0.5)
        self.stt = Transcriber()
        self.early = ThreadPoolExecutor(1, thread_name_prefix="early-stt")
        self.is_user = VoiceId()
        lap("Whisper loaded and warmed up")
        self.boot("warming up the voice", 0.75)
        self.speaker = Speaker()
        self.frames: queue.Queue[np.ndarray] = queue.Queue()
        self.state = AssistantState.STANDBY
        self.history: list[dict] = []  # this conversation's turns (see KEEP_CONVERSATION_S)
        self.idle_since, self.idle_wall = 0.0, datetime.now(reminders.TZ)  # when Alfred last went to standby
        self.turn_id = 0  # bumping it cancels an in-flight reply (barge-in)
        self.last_wake = 0.0
        self.checked_at = time.time()  # last proactive check-in
        self.cards_said_on = ""
        self.approval_bg = False  # the approval being asked belongs to a background task
        self.vision, self.camera_on, self.gesture_mode = None, False, False  # gestures (voice_daemon/vision.py)
        self.gestures: queue.Queue = queue.Queue()  # commands from the vision process, handled on the audio thread
        self.woken_once = False  # after the first "wake up, Alfred", the name alone wakes him
        self.carry = ""  # first half of a question cut off by a pause (see barge-in)
        self.barge = deque(maxlen=BARGE_WINDOW)  # recent frames: was it the user talking?
        self.recent = deque(maxlen=8)  # the last 640 ms of audio, so a barge-in keeps its first words
        self.approvals = ApprovalStore()  # the gateway's queue (also shown in the web chat)
        self.approval = None  # the request Alfred is asking about out loud
        self.approval_retry = False
        self.asked_utc, self.asked_mono = datetime.now(UTC), 0.0
        self.routines_ran: set[tuple[str, str]] = set()  # (routine, date) started by schedule
        self.battery_warned: set[int] = set()
        self.indexer: subprocess.Popen | None = None
        self.indexed_at = 0.0  # low-battery levels already said this discharge

    # ---- events --------------------------------------------------------------
    def set_state(self, s: AssistantState) -> None:
        self.state = s
        self.bus.publish("voice", {"event_type": "state", "state": s.value})

    def emit(self, **kw) -> None:
        self.bus.publish("voice", VoiceEvent(**kw).model_dump(mode="json"))

    # ---- the reply worker ------------------------------------------------------
    def reply(self, text: str, turn: int) -> None:
        self.history.append({"role": "user", "content": text})
        self.set_state(AssistantState.THINKING)
        thinking()
        said, buf, self.t_ask = [], "", time.perf_counter()
        self.asked_utc, self.asked_mono = datetime.now(UTC), time.monotonic()
        try:
            with httpx.stream("POST", API, timeout=120, json={
                    "model": MODEL, "stream": True, "messages": self.history[-12:]}) as r:
                for line in r.iter_lines():
                    if turn != self.turn_id:
                        return  # barged in
                    if not line.startswith("data: ") or line == "data: [DONE]":
                        continue
                    buf += json.loads(line[6:])["choices"][0].get("delta", {}).get("content") or ""
                    *ready, buf = CLAUSE_END.split(buf)  # speak each finished clause right away
                    for clause in ready:
                        if not self.speak(clause, turn):
                            return
                        said.append(clause)
            if buf.strip() and self.speak(buf, turn):
                said.append(buf)
        except httpx.HTTPError as exc:
            log.warning("LLM request failed: %s", exc)
            self.speak(phrase("no_brain"), turn)
        finally:
            if said:
                self.history.append({"role": "assistant", "content": " ".join(said)})
            if turn == self.turn_id:
                self.listen(follow_up=True)

    def speak(self, text: str, turn: int) -> bool:
        if turn != self.turn_id:
            return False
        text = MARKDOWN.sub("", text).strip()
        if not text:
            return True
        if self.t_ask is not None:  # first words of this reply
            self.quiet_lines = []
            secs = time.perf_counter() - self.t_ask
            self.t_ask = None
            log.info("speaking %.2f s after the question was sent", secs)
            self.bus.publish("voice", {"event_type": "latency", "seconds": round(secs, 2)})  # for the HUD
        # His reply can stream in while an approval question is open; spoken then, it talked over
        # the question and was recorded as the answer (2026-12-20 log). Hold it until settled.
        while self.approval is not None and turn == self.turn_id:
            time.sleep(0.05)
        if turn != self.turn_id:
            return False
        if self.quiet:  # written on the HUD instead of spoken
            from core.tools import whiteboard
            self.quiet_lines.append(text)
            whiteboard.show("ALFRED", self.quiet_lines[-8:])
            return turn == self.turn_id
        self.set_state(AssistantState.SPEAKING)
        ok = self.speaker.say(text) and turn == self.turn_id
        if ok:  # back to thinking between clauses: approvals are only asked while thinking
            self.set_state(AssistantState.THINKING)
        return ok

    # ---- listening ---------------------------------------------------------------
    def listen(self, follow_up: bool = False) -> None:
        self.utter, self.heard_speech, self.silence_s = [], False, 0.0
        self.listen_started = time.monotonic()
        self.peak_p = self.peak_level = 0.0  # for the "no speech" log line
        self.spec = None
        self.listen_limit = FOLLOW_UP_S if follow_up else NO_SPEECH_S
        self.vad.reset_states()
        self.set_state(AssistantState.LISTENING)

    def standby(self) -> None:
        if self.approval is not None:  # no answer: that is a no
            self.settle_approval(False, "no answer")
        self.idle_since = time.monotonic()
        self.idle_wall = datetime.now(reminders.TZ)
        self.carry = ""
        self.phrase, self.phrase_speech, self.phrase_silence = [], 0, 0.0
        self.vad.reset_states()
        self.set_state(AssistantState.STANDBY)

    def on_wake(self, source: str) -> None:
        if time.monotonic() - self.last_wake < WAKE_COOLDOWN:
            return
        self.last_wake = time.monotonic()
        self.woken_once = True
        log.info("woke (%s)", source)
        if time.monotonic() - self.idle_since > KEEP_CONVERSATION_S:
            self.history.clear()  # a new conversation
        self.turn_id += 1
        self.speaker.stop()
        self.emit(event_type="double_clap" if source == "clap_dsp" else "wake", trigger_source=source)
        chime()
        if time.monotonic() - self.idle_since > AWAY_SUMMARY_S and (news := away_summary(self.idle_wall)):
            self.speaker.say(news)
            self.drain()
        self.listen()

    def echoing(self) -> bool:
        return time.monotonic() - self.speaker.done_at < ECHO_TAIL_S

    def drain(self) -> None:
        """Drop what the mic heard while he spoke on this thread, or it is taken as the reply."""
        while not self.frames.empty():
            self.frames.get_nowait()

    def hard_kill(self, source: str) -> None:
        log.info("hard kill (%s)", source)
        self.emit(event_type="hard_kill", trigger_source=source)
        self.set_state(AssistantState.SHUTTING_DOWN)
        self.speaker.stop()
        stop_everything(lambda: self.speaker.say(phrase("shutdown")))

    def end_utterance(self) -> None:
        audio = np.concatenate(self.utter).astype(np.float32) / 32768
        t0 = time.perf_counter()
        spec, self.spec = self.spec, None
        text, lang = spec.result() if spec is not None else self.stt(audio)  # early one: mostly done by now
        text = WAKE_ECHO.sub("", text)
        if self.carry:
            text, self.carry = f"{self.carry} {text}".strip(), ""
        self.emit(event_type="transcript", transcript=text, language=lang,
                  latency_ms=(time.perf_counter() - t0) * 1000)
        log.info("heard (%s, %.2f s%s): %s", lang, time.perf_counter() - t0, ", early" if spec else "", text)
        self.act(text, audio)

    def act(self, text: str, audio: np.ndarray) -> None:
        """What to do with something the user said: the fixed commands first, then Alfred."""
        if KILL.search(text):  # deterministic, upstream of the LLM
            self.hard_kill("regex")
        if self.approval is not None:  # only the user's own voice can approve
            mine = self.is_user(audio)
            return self.answer_approval(text if mine else "", unsure=not mine and decide(text) is not None)
        if (words := spoken_text(text)) is not None:  # "type this ...": straight into the focused app
            words = cleanup(words, exact=bool(EXACT.match(text)))
            try:
                app = type_text(words)
                log.info("typed %d characters into %s", len(words), app)
            except PermissionError as exc:
                log.info("not typing into %s", exc)
                self.speaker.say(phrase("no_typing"))
            return self.listen(follow_up=True)
        if BACKGROUND.search(text) and (job := BACKGROUND.sub(" ", text).strip(" ,.")):
            return self.start_background(job)
        if STOP.search(text):  # cancel what he is doing; don't send "stop" on as a question
            self.carry = ""
            self.turn_id += 1
            self.speaker.stop()
            log.info("stopped by the user")
            for pending in self.approvals.list_pending():  # questions from what was stopped
                self.approvals.update_status(pending.id, STATUS_DENIED)
            self.speaker.say(phrase("stopped"))
            self.drain()
            return self.listen(follow_up=True)
        if lecture.STOP.search(text) and self.recorder is not None:
            self.stop_lecture()
            return self.standby()
        if lecture.START.search(text) and self.recorder is None:
            self.recorder = lecture.Recorder()
            log.info("recording a lecture to %s", self.recorder.path)
            self.speaker.say(phrase("lecture_on"))
            self.drain()
            return self.standby()
        if (m := GESTURE_MODE.search(text)):  # camera on for gestures until "gestures off"
            self.gesture_mode = (m.group(4) or "on").lower() == "on"
            self.speaker.say(phrase("gestures_on" if self.gesture_mode else "gestures_off"))
            self.drain()
            return self.listen(follow_up=True)
        if FOCUS_ON.search(text):
            self.focus_until = time.time() + FOCUS_S
            log.info("focus mode for %d min", FOCUS_S // 60)
            self.speaker.say(phrase("focus_on"))
            return self.standby()
        if QUIET_ON.search(text):
            self.quiet = True
            log.info("quiet mode")
            self.speaker.say(phrase("quiet_on"))
            return self.standby()
        if (perf := performance.wanted(text)) is not None:
            if not perf:
                self.quiet, self.focus_until = False, 0.0
            performance.set_mode(perf)
            self.speaker.say(phrase("perf_on" if perf else "perf_off"))
            self.drain()
            return self.standby()
        if EARTH_SHOW.search(text):  # only ever opened on request
            from core.tools.earth import EarthTool
            EarthTool().execute(action="show")
            log.info("earth opened by voice")
            self.speaker.say(phrase("earth_on"))
            self.drain()
            return self.listen(follow_up=True)
        if len(text.split()) <= 8 and earth_open() and (cmd := earth_command(text)):  # the Earth view on the HUD
            from core.tools.earth import EarthTool
            EarthTool().execute(action=cmd)
            log.info("earth by voice: %s", cmd)
            self.speaker.say(phrase("holo_closed") if cmd == "close" else {"zoom_in": "Closer, sir.", "zoom_out": "Further out, sir.",
                             "satellite": "Satellite view, sir.", "globe": "Globe view, sir."}[cmd])
            self.drain()
            return self.listen(follow_up=True)
        if HOLO_CLOSE.search(text) and hologram_open():
            from core.tools.whiteboard import close
            close()
            log.info("whiteboard closed by voice")
            self.speaker.say(phrase("holo_closed"))
            self.drain()
            return self.listen(follow_up=True)
        if STAND_DOWN.search(text):
            self.emit(event_type="standby", trigger_source="regex")
            self.speaker.say(phrase("stand_down"))
            return self.standby()
        if text and (yt := quick.youtube(text)) is not None:  # skip 30 seconds, captions...: no brain
            log.info("youtube: %s", text)
            if yt:
                self.speaker.say(yt)
            else:
                chime()
            return self.standby()
        if text and quick.media(text):  # pause / play / next song: done, no reply needed
            log.info("media key: %s", text)
            chime()
            return self.standby()
        if text and (said := quick.answer(text, datetime.now(reminders.TZ))):  # time, date...: no brain needed
            log.info("quick answer: %s", said)
            self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": said}]
            self.speaker.say(said)
            self.drain()
            return self.listen(follow_up=True)
        if not text:  # only the wake word, or noise: keep listening (times out to standby)
            return self.listen()
        self.turn_id += 1
        threading.Thread(target=self.reply, args=(text, self.turn_id), daemon=True).start()

    # ---- the audio loop ------------------------------------------------------------
    def on_frame(self, f: np.ndarray) -> None:
        if self.gestures is not None and not self.gestures.empty():
            self.handle_gestures()
        if self.wake and self.wake.predict(f).get(self.kill_key, 0) > KILL_THRESHOLD:  # in any state
            return self.hard_kill("oww")
        if self.state == AssistantState.STANDBY:
            if self.clap.process(f):
                return self.on_wake("clap_dsp")
            return self.standby_phrase(f)

        # 640-sample chunks split the 1280-sample frame evenly; the default 480 leaves a 320-sample
        # scrap each frame that degrades the VAD's state until real speech scores under 0.5.
        p = self.vad.predict(f, frame_size=640)
        if self.state in (AssistantState.THINKING, AssistantState.SPEAKING):
            # Real headset speech rarely holds above 0.8 for two frames in a row, so use SPEECH_P.
            # On laptop speakers his voice reaches the mic ~20x louder than the user's, and echo
            # cancellation (speexdsp, measured) could not separate them: while he talks, only
            # headphones allow voice barge-in.
            headset = headphones_active()
            echo = not headset and self.echoing()
            user = p > SPEECH_P and (headset or (self.state == AssistantState.THINKING and not echo))
            # On speakers a double clap is the interrupt: sharp enough to stand out from his voice.
            # Not during an approval question: his voice set it off there, and cutting the question
            # short gains nothing (the user can answer as soon as he stops).
            clapped = (self.state == AssistantState.SPEAKING and not headset and self.approval is None
                       and self.clap.process(f))
            self.barge.append(user)
            self.recent.append(f)
            if clapped:
                self.recent.clear()  # those frames are his voice and the clap, not the start of a request
            if clapped or sum(self.barge) >= BARGE_HITS:
                log.info("interrupted by the user (%s)", "clap" if clapped else "voice")
                self.barge.clear()
                if self.state == AssistantState.THINKING and self.history[-1:] and \
                        self.history[-1]["role"] == "user" and \
                        time.monotonic() - self.asked_mono < JOIN_S:
                    # Just sent, so the user paused mid-question: join the two halves. Later than
                    # that it is a new request (or "stop"), not more of the old one.
                    self.carry = self.history.pop()["content"]
                self.turn_id += 1
                self.speaker.stop()
                self.listen(follow_up=True)
                # The words that triggered the barge-in are the start of what the user is saying.
                self.utter, self.heard_speech = list(self.recent), True
                self.recent.clear()
            return

        # LISTENING
        if not self.heard_speech and self.echoing() and not headphones_active():
            return  # his own echo, not the start of an answer
        self.utter.append(f)
        self.peak_p, self.peak_level = max(self.peak_p, p), max(self.peak_level, float(np.abs(f).max()))
        if p > SPEECH_P:
            self.heard_speech, self.silence_s = True, 0.0
            self.spec = None  # still talking: an early transcript would miss the end
        elif self.heard_speech:
            self.silence_s += 0.08
            if self.spec is None and self.early and self.silence_s >= EARLY_STT_S:
                self.spec = self.early.submit(self.stt, np.concatenate(self.utter).astype(np.float32) / 32768)
        elapsed = time.monotonic() - self.listen_started
        if self.heard_speech and (self.silence_s >= END_SILENCE_S or elapsed > MAX_UTTER_S):
            self.end_utterance()
        elif not self.heard_speech:
            if elapsed > self.listen_limit and self.carry:  # the rest never came: answer the first half
                text, self.carry = self.carry, ""
                self.turn_id += 1
                threading.Thread(target=self.reply, args=(text, self.turn_id), daemon=True).start()
            elif elapsed > self.listen_limit:
                log.info("no speech for %.0f s, back to standby (loudest %.0f dBFS, speech score %.2f of %.2f)",
                         self.listen_limit, 20 * np.log10(max(self.peak_level, 1) / 32768), self.peak_p, SPEECH_P)
                self.standby()
            elif len(self.utter) > 4:
                self.utter.pop(0)  # keep 320 ms of lead-in before speech starts

    # ---- spoken approvals and reminders (background thread) ---------------------------------
    def watch(self) -> None:
        """Every second: ask out loud about a gateway request raised by the current question,
        and, while on standby, say any reminder that is due."""
        while True:
            time.sleep(1)
            self.update_camera()
            try:
                if self.state == AssistantState.THINKING and self.approval is None:
                    asked = self.asked_utc.isoformat()
                    mine = [a for a in self.approvals.list_pending() if a.created_at >= asked]
                    if mine:
                        self.ask_approval(mine[0])
                elif self.state == AssistantState.STANDBY and self.approval is None and \
                        (bg := tasks.running()) and (mine := [a for a in self.approvals.list_pending()
                                                              if a.created_at >= self.bg_since(bg)]):
                    self.approval_bg = True  # a background task needs a yes or no
                    self.ask_approval(mine[0])
                elif self.state == AssistantState.STANDBY:
                    for t in tasks.unannounced():  # "your task is done, sir"
                        tasks.mark_announced(t["id"])
                        self.say_line(phrase("task_done" if t["status"] == "done" else "task_failed",
                                             task=t["text"][:80], result=first_sentences(t["result"])))
                    if time.time() - self.checked_at > checkin.EVERY_S:
                        self.checked_at, last = time.time(), datetime.now(reminders.TZ) - timedelta(seconds=checkin.EVERY_S)
                        now = datetime.now(reminders.TZ)
                        if not checkin.quiet(now) and time.time() > self.focus_until:
                            line, cards_said = checkin.gather(now, last, self.cards_said_on)
                            if cards_said:
                                self.cards_said_on = f"{now:%Y-%m-%d}"
                            if line:
                                self.say_line(line)
                    for rid, due, text in reminders.due_now():
                        if reminders.finish(rid):  # say each reminder once
                            self.say_reminder(due, text)
                    now = datetime.now(reminders.TZ)
                    for name in schedule.due(schedule.load(), now, self.routines_ran):
                        self.routines_ran.add((name, f"{now:%Y-%m-%d}"))
                        self.start_routine(name)
                    self.refresh_file_index()
                    if (b := sensors_battery()) and schedule.battery_due(
                            round(b.percent), b.power_plugged, self.battery_warned):
                        self.set_state(AssistantState.SPEAKING)
                        self.speaker.say(phrase("battery", percent=round(b.percent)))
                        self.set_state(AssistantState.STANDBY)
            except Exception:
                log.exception("watcher error")

    def ask_approval(self, action) -> None:
        self.approval, self.approval_retry = action, False
        req = action.payload
        log.info("asking approval for %s on %s", req.get("tool_name"), req.get("target_resource"))
        self.set_state(AssistantState.SPEAKING)
        self.speaker.say(question(req.get("tool_name", ""), str(req.get("target_resource", ""))))
        self.listen()

    def answer_approval(self, text: str, unsure: bool = False) -> None:
        verdict = decide(text)
        if verdict is None and not self.approval_retry:
            self.approval_retry = True
            self.speaker.say(phrase("voice_unsure" if unsure else "approve_again"))
            self.drain()
            return self.listen()
        self.finish_approval(bool(verdict), text)

    def finish_approval(self, verdict: bool, heard: str, line: str | None = None) -> None:
        # Say the verdict first and settle last: settling releases the held reply, and if it
        # started talking before this set THINKING, his own voice counted as the user's (it
        # barged in and reopened YouTube, 2026-12-20 log).
        self.speaker.say(line or phrase("approved" if verdict else "denied"))
        self.drain()
        if self.approval_bg:  # nobody is waiting on this conversation: back to standby
            self.approval_bg = False
            self.settle_approval(verdict, heard)
            return self.standby()
        self.set_state(AssistantState.THINKING)  # the reply carries on once the tool has run
        self.settle_approval(verdict, heard)

    def gesture_approval(self, name: str, face: str) -> None:
        """Thumbs down denies. Thumbs up approves only with the user's face alone in view, and
        never a high-risk request (no liveness check: a photo could pass); no face = deny."""
        if name == "thumb_down":
            return self.finish_approval(False, "thumbs down")
        req = self.approval.payload
        if str(req.get("risk_level")) == "HIGH" and req.get("tool_name") not in THUMBS_OK_HIGH:
            self.speaker.say(phrase("gesture_voice_only"))
            self.drain()
            return self.listen()
        if face != "me":
            return self.finish_approval(False, f"thumbs up, face {face}", phrase(f"face_{face}"))
        self.finish_approval(True, "thumbs up, face recognised")

    # ---- gestures (vision process) -------------------------------------------------------------
    def start_vision(self) -> None:
        """The vision process keeps its models loaded (4 s to load) and opens the camera only when
        told. Skipped when the models aren't installed."""
        from voice_daemon.vision import GESTURE_MODEL
        if not GESTURE_MODEL.exists():
            return
        self.vision = subprocess.Popen(
            [sys.executable, "-m", "voice_daemon.vision"], cwd=ROOT, text=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)

        def read() -> None:
            for line in self.vision.stdout:
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if msg.get("type") == "command":
                    self.gestures.put(msg)
                elif msg.get("type") == "ready":
                    log.info("gestures ready (face enrolled: %s)", msg.get("enrolled"))
        threading.Thread(target=read, daemon=True).start()

    def camera_wanted(self) -> bool:
        return self.gesture_mode  # privacy: only when the user says "gesture mode on"

    def update_camera(self) -> None:
        want = self.vision is not None and self.vision.poll() is None and self.camera_wanted()
        if want != self.camera_on:
            try:
                self.vision.stdin.write("on\n" if want else "off\n")
                self.vision.stdin.flush()
                self.camera_on = want
                self.bus.publish("voice", {"event_type": "camera", "on": want})  # the HUD shows a badge
                log.info("camera %s", "on" if want else "off")
            except (OSError, AttributeError):
                self.vision = None

    def handle_gestures(self) -> None:
        while not self.gestures.empty():
            g = self.gestures.get_nowait()
            log.info("gesture %s (face %s)", g["name"], g.get("face"))
            if g["name"] in ("thumb_up", "thumb_down") and self.approval is not None:
                self.gesture_approval(g["name"], g.get("face", "none"))
            elif g["name"] == "open_palm" and self.state in (AssistantState.SPEAKING, AssistantState.THINKING):
                self.turn_id += 1  # cancel the reply, like a clap
                self.speaker.stop()
                self.listen(follow_up=True)

    def settle_approval(self, approved: bool, heard: str) -> None:
        self.approvals.update_status(self.approval.id, STATUS_APPROVED if approved else STATUS_DENIED)
        log.info("%s by voice (%s)", "approved" if approved else "denied", heard)
        self.approval = None

    def refresh_file_index(self) -> None:
        """Every 30 min on standby: update the file index in its own low-priority process."""
        busy = self.indexer is not None and self.indexer.poll() is None
        if busy or time.monotonic() - self.indexed_at < INDEX_EVERY_S:
            return
        self.indexed_at = time.monotonic()
        self.indexer = subprocess.Popen(
            [sys.executable, "-m", "shared.file_index"], cwd=ROOT,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW)

    def start_routine(self, name: str) -> None:
        """A scheduled routine: ask Alfred exactly as if the user had, so it runs through the
        gateway and he speaks the result."""
        log.info("scheduled routine %s", name)
        self.turn_id += 1
        threading.Thread(target=self.reply, args=(f"Run my {name} routine.", self.turn_id),
                         daemon=True).start()

    def start_background(self, job: str) -> None:
        """Work on a request while the user carries on; announce the result when done."""
        tid = tasks.add(job)
        log.info("background task %s: %s", tid, job)
        self.speaker.say(phrase("on_it"))
        self.drain()

        def work() -> None:
            try:
                r = httpx.post(API, timeout=900, json={"model": MODEL, "messages": [
                    {"role": "user", "content": job + BG_NOTE}]})
                r.raise_for_status()
                tasks.finish(tid, r.json()["choices"][0]["message"]["content"] or "Done.")
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                tasks.finish(tid, f"It failed ({type(exc).__name__}).", ok=False)
        threading.Thread(target=work, daemon=True).start()
        self.listen(follow_up=True)

    def bg_since(self, running: list[dict]) -> str:
        return datetime.fromtimestamp(min(t["started"] for t in running), UTC).isoformat()

    def stop_lecture(self) -> None:
        path, self.recorder = self.recorder.stop(), None
        tid = tasks.add(f"lecture notes for {path.stem}")
        log.info("lecture saved: %s; processing as task %s", path, tid)
        lecture.start_processing(path, MODEL, tid)
        self.speaker.say(phrase("lecture_off"))

    def say_line(self, text: str) -> None:
        """Say something unprompted from standby (check-ins, finished tasks)."""
        log.info("said unprompted: %s", text[:120])
        self.set_state(AssistantState.SPEAKING)
        chime()
        self.speaker.say(text)
        self.set_state(AssistantState.STANDBY)

    def say_reminder(self, due: datetime, text: str) -> None:
        late = datetime.now(reminders.TZ) - due > timedelta(minutes=5)
        self.set_state(AssistantState.SPEAKING)
        chime()
        self.speaker.say(phrase("late_reminder" if late else "reminder", text=text))
        self.set_state(AssistantState.STANDBY)

    def standby_phrase(self, f: np.ndarray) -> None:
        """On standby, transcribe each short phrase and wake on "wake up, Alfred" or, once he has
        been woken since start-up, on his name alone; words after the name are the request."""
        self.phrase.append(f)
        if self.vad.predict(f, frame_size=640) > SPEECH_P:
            self.phrase_speech, self.phrase_silence = self.phrase_speech + 1, 0.0
        elif self.phrase_speech:
            self.phrase_silence += 0.08
        if not self.phrase_speech:
            del self.phrase[:-4]  # keep 320 ms of lead-in
        elif len(self.phrase) * 0.08 > (COMMAND_MAX_S if self.woken_once else PHRASE_MAX_S):  # too long: start over
            self.phrase, self.phrase_speech, self.phrase_silence = [], 0, 0.0
        elif self.phrase_silence >= PHRASE_END_S:
            audio, speech_s = self.phrase, self.phrase_speech * 0.08
            self.phrase, self.phrase_speech, self.phrase_silence = [], 0, 0.0
            if speech_s >= PHRASE_MIN_S:
                pcm = np.concatenate(audio).astype(np.float32) / 32768
                text, _ = self.stt(pcm, hint="Alfred." if self.woken_once else "Wake up, Alfred.")
                if KILL.search(text):
                    return self.hard_kill("regex")
                if performance_mode() and performance.wanted(text) is False and self.is_user(pcm):
                    log.info("heard on standby: %s", text)  # "normal mode" alone, no wake word needed
                    return self.act(text, pcm)
                named = WAKE_PHRASE.search(text) or (self.woken_once and NAME.search(text)
                                                     and not STAND_DOWN.search(text))
                if named and self.is_user(pcm):
                    self.on_wake("stt" if WAKE_PHRASE.search(text) else "name")
                    if request := after_name(text):  # "Alfred, open Chrome": go straight to it
                        log.info("heard with the wake word: %s", request)
                        self.act(request, pcm)
                elif NAME.search(text) or "wake" in text.lower():  # near miss: log it to tune the pattern
                    log.info("wake phrase not matched: %r", text)

    def boot(self, step: str, progress: float) -> None:
        """Start-up progress for the HUD's boot screen, which stays up until progress is 1."""
        self.bus.publish("voice", {"event_type": "boot", "step": step, "progress": progress})

    def run(self) -> None:
        earth_reset()
        self.start_vision()
        threading.Thread(target=hotkey_loop, daemon=True).start()
        threading.Thread(target=self.watch, daemon=True).start()
        self.standby()
        announced = False
        while True:
            # A mic that is unplugged just stops delivering frames, with no error. When that
            # happens, re-scan devices (PortAudio only lists them at start-up) and reopen on
            # Windows' current default mic.
            sd._terminate()
            sd._initialize()
            try:
                stream = sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=FRAME,
                                        callback=lambda d, *_: self.frames.put(d[:, 0].copy()))
            except sd.PortAudioError as exc:  # e.g. a USB headset that came back half-working
                log.warning("can't open the mic (%s); retrying in %.0f s", exc, MIC_RETRY_S)
                time.sleep(MIC_RETRY_S)
                continue
            with stream:
                log.info("listening on '%s' for 'wake up alfred' or a double clap",
                         sd.query_devices(kind="input")["name"])
                if not announced:  # once per start, not on every mic reconnect
                    announced = True
                    self.boot("all systems running", 1.0)

                    def announce() -> None:  # timed to the HUD's reactor flaring up (boot animation)
                        time.sleep(BOOT_LINE_DELAY_S)
                        self.speaker.say("All systems running, sir.")
                    threading.Thread(target=announce, daemon=True).start()
                while True:
                    try:
                        frame = self.frames.get(timeout=MIC_STALL_S)
                    except queue.Empty:
                        log.warning("no audio for %.0f s (mic unplugged?); switching mics", MIC_STALL_S)
                        break
                    if self.recorder and not self.recorder.write(frame):
                        self.stop_lecture()  # 3 hours: stop by itself
                    self.on_frame(frame)


def hotkey_loop() -> None:
    """Ctrl+Alt+Shift+K anywhere in Windows: hard kill (backup to the spoken phrase)."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    MOD = 0x0001 | 0x0002 | 0x0004 | 0x4000  # ALT | CTRL | SHIFT | NOREPEAT
    if not user32.RegisterHotKey(None, 1, MOD, ord("K")):
        log.warning("Ctrl+Alt+Shift+K is taken by another app; hotkey kill unavailable")
        return
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == 0x0312:  # WM_HOTKEY
            stop_everything()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    import faulthandler
    faulthandler.enable()  # a native crash (audio, ONNX) otherwise dies with nothing in voice.err.log
    VoiceDaemon().run()
