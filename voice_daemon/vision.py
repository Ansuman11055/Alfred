"""Gesture control and face ID (PRD FR-10; notes in gesture_notes.md, from SpaceX's "The Future
of Design"). Runs as its own process, started by the voice daemon:

    python -m voice_daemon.vision          (stdin: "on" / "off" / "quit"; stdout: JSON lines)

The models stay loaded; the camera is open only between "on" and "off". Frames are processed in
memory and dropped: nothing is saved, and nothing leaves the PC. While the camera is on, a small
copy (240x180) goes over the local bus to the HUD's preview, so the user sees what it sees.

stdout (to the voice daemon): {"type": "command", "name": "thumb_up" | "thumb_down" | "open_palm",
  "face": "me" | "none" | "many" | "other"} once per held gesture (0.3 s), and {"type": "ready"}.
bus topic "gesture" (to the HUD): {"type": "hand", ...} 30 times a second while a hand is seen:
  grab (bool), x, y (smoothed palm centre, 0-1), and with two grabbing hands, zoom (ratio to the
  distance when both closed) - the HUD turns/zooms/flings the Earth view or hologram from these.

Face rule: approve needs exactly one face in view and it must be the user's (enrolled with
scripts/setup_alfred.py --face). No liveness check: a photo could pass, so high-risk approvals
stay voice-only (gateway risk HIGH, decided in the voice daemon)."""
import base64
import json
import math
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np

from shared.vault import vault_dir

MODELS = vault_dir() / "models"
GESTURE_MODEL = MODELS / "gesture" / "gesture_recognizer.task"
FACE_DET = MODELS / "face" / "face_detection_yunet_2023mar.onnx"
FACE_REC = MODELS / "face" / "face_recognition_sface_2021dec.onnx"
FACE_PRINT = MODELS / "face" / "me.npy"  # from setup (--face): kept for good
FACE_LEARNED = MODELS / "face" / "me_learned.npy"  # added as hair and beard change, newest LEARN_MAX
LEARN_SCORE = 0.5  # only learn from clear matches (the bar to pass is FACE_MATCH)
LEARN_EVERY_S = 30.0
LEARN_MAX = 200
BASE_MAX = 100  # setup prints kept when --face is run again (it adds, never replaces)
FACE_MATCH = 0.363  # SFace cosine threshold (OpenCV's published value for the same person)
HOLD_S = 0.3  # a command gesture must be held this long
PREVIEW_EVERY_S = 0.1  # 10 small frames a second to the HUD's camera preview (local bus only)
COMMANDS = {"Thumb_Up": "thumb_up", "Thumb_Down": "thumb_down", "Open_Palm": "open_palm"}
GRAB_ON, GRAB_OFF = 0.25, 0.35  # pinch gap / hand size: closes below ON, opens above OFF
W, H = 640, 480


class OneEuro:
    """One-Euro filter: steady when the hand is still, quick when it moves (Casiez et al. 2012)."""

    def __init__(self, min_cutoff: float = 1.2, beta: float = 0.02) -> None:
        self.min_cutoff, self.beta, self.x, self.dx, self.t = min_cutoff, beta, None, 0.0, None

    @staticmethod
    def _a(cutoff: float, dt: float) -> float:
        r = 2 * math.pi * cutoff * dt
        return r / (r + 1)

    def __call__(self, x: float, t: float) -> float:
        if self.x is None:
            self.x, self.t = x, t
            return x
        dt = max(t - self.t, 1e-3)
        dx = (x - self.x) / dt
        self.dx += self._a(1.0, dt) * (dx - self.dx)
        self.x += self._a(self.min_cutoff + self.beta * abs(self.dx), dt) * (x - self.x)
        self.t = t
        return self.x


def pinch_ratio(lm) -> float:
    """Thumb-tip to index-tip gap divided by hand size (wrist to middle knuckle)."""
    d = lambda a, b: math.hypot(lm[a].x - lm[b].x, lm[a].y - lm[b].y)
    return d(4, 8) / max(d(0, 9), 1e-6)


class Grab:
    """Grab state with hysteresis, so a half-closed hand doesn't flicker."""

    def __init__(self) -> None:
        self.on = False

    def update(self, ratio: float, fist: bool) -> bool:
        if fist or ratio < GRAB_ON:
            self.on = True
        elif ratio > GRAB_OFF:
            self.on = False
        return self.on


class Hold:
    """Fires once when the same command gesture has been held HOLD_S; re-arms when it changes."""

    def __init__(self) -> None:
        self.name, self.since, self.fired = None, 0.0, False

    def update(self, name: str | None, t: float) -> str | None:
        if name != self.name:
            self.name, self.since, self.fired = name, t, False
            return None
        if name and not self.fired and t - self.since >= HOLD_S:
            self.fired = True
            return name
        return None


def learn(learned: np.ndarray | None, e: np.ndarray, score: float, now: float, last: float) -> np.ndarray | None:
    """The learned prints with e added, or None to leave them: only a clear match (LEARN_SCORE),
    at most every LEARN_EVERY_S, keeping the newest LEARN_MAX. The setup prints never change, so
    a slow drift can't walk the print away from the user."""
    if score < LEARN_SCORE or now - last < LEARN_EVERY_S:
        return None
    rows = e[None, :] if learned is None else np.vstack([learned, e[None, :]])
    return rows[-LEARN_MAX:]


def face_verdict(scores: list[float]) -> str:
    """scores: best match to the user's print for each face in view."""
    if not scores:
        return "none"
    if len(scores) > 1:
        return "many"
    return "me" if scores[0] >= FACE_MATCH else "other"


class Vision:
    def __init__(self) -> None:
        import cv2
        import mediapipe as mp
        from mediapipe.tasks import python as mpt
        from mediapipe.tasks.python import vision as mpv
        self.cv2, self.mp = cv2, mp
        self.rec = mpv.GestureRecognizer.create_from_options(mpv.GestureRecognizerOptions(
            base_options=mpt.BaseOptions(model_asset_path=str(GESTURE_MODEL)),
            running_mode=mpv.RunningMode.VIDEO, num_hands=2,
            min_hand_detection_confidence=0.6, min_tracking_confidence=0.5))
        self.det = cv2.FaceDetectorYN.create(str(FACE_DET), "", (W, H))
        self.frec = cv2.FaceRecognizerSF.create(str(FACE_REC), "")
        self.base = np.load(FACE_PRINT) if FACE_PRINT.exists() else None
        self.learned = np.load(FACE_LEARNED) if FACE_LEARNED.exists() else None
        self.me = self.base if self.learned is None or self.base is None else np.vstack([self.base, self.learned])
        self.last_learn = self.last_look = self.last_preview = 0.0
        self.cap, self.on = None, False
        self.hold, self.grabs = Hold(), [Grab(), Grab()]
        self.fx, self.fy = [OneEuro(), OneEuro()], [OneEuro(), OneEuro()]
        self.zoom0 = None
        from voice_daemon.bus import BusClient
        self.bus = BusClient()

    # ---- face -------------------------------------------------------------------------------
    def embed_faces(self, frame) -> list[np.ndarray]:
        _, faces = self.det.detect(frame)
        out = []
        for f in faces if faces is not None else []:
            crop = self.frec.alignCrop(frame, f)
            e = self.frec.feature(crop).flatten()
            out.append(e / (np.linalg.norm(e) + 1e-9))
        return out

    def face_check(self, frame) -> str:
        if self.me is None:
            return "none"  # not enrolled: a thumbs-up can never approve
        embs = self.embed_faces(frame)
        scores = [float(np.max(self.me @ e)) for e in embs]
        if len(embs) == 1:
            self.maybe_learn(embs[0], scores[0])
        return face_verdict(scores)

    def maybe_learn(self, e: np.ndarray, score: float) -> None:
        """Follow slow changes (hair, beard, glasses) from clear matches of the user."""
        now = time.monotonic()
        new = learn(self.learned, e, score, now, self.last_learn)
        if new is None:
            return
        self.learned, self.last_learn = new, now
        np.save(FACE_LEARNED, new.astype(np.float32))
        self.me = np.vstack([self.base, new])

    # ---- loop -------------------------------------------------------------------------------
    def set_camera(self, on: bool) -> None:
        if on and self.cap is None:
            self.cap = self.cv2.VideoCapture(0, self.cv2.CAP_DSHOW)
            self.cap.set(self.cv2.CAP_PROP_FRAME_WIDTH, W)
            self.cap.set(self.cv2.CAP_PROP_FRAME_HEIGHT, H)
        elif not on and self.cap is not None:
            self.cap.release()
            self.cap = None
        self.on = on

    def step(self) -> None:
        ok, frame = self.cap.read()
        if not ok:
            time.sleep(0.05)
            return
        frame = self.cv2.flip(frame, 1)  # mirror: your right hand moves right on screen
        t = time.monotonic()
        if t - self.last_preview >= PREVIEW_EVERY_S:  # the HUD's mini screen: what the camera sees
            self.last_preview = t
            ok, jpg = self.cv2.imencode(".jpg", self.cv2.resize(frame, (240, 180)), [self.cv2.IMWRITE_JPEG_QUALITY, 60])
            if ok:
                self.bus.publish("camera", {"jpg": base64.b64encode(jpg.tobytes()).decode()})
        rgb = self.cv2.cvtColor(frame, self.cv2.COLOR_BGR2RGB)
        res = self.rec.recognize_for_video(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb), int(t * 1000))
        names = [g[0].category_name for g in res.gestures]
        cmd = next((COMMANDS[n] for n in names if n in COMMANDS), None)
        if fired := self.hold.update(cmd, t):
            emit({"type": "command", "name": fired,
                  "face": self.face_check(frame) if fired == "thumb_up" else "n/a"})
        hands = []
        for i, lm in enumerate(res.hand_landmarks[:2]):
            grab = self.grabs[i].update(pinch_ratio(lm), names[i] == "Closed_Fist")
            hands.append({"grab": grab, "x": self.fx[i](lm[9].x, t), "y": self.fy[i](lm[9].y, t)})
        for g in self.grabs[len(hands):]:
            g.on = False
        msg = {"type": "hand", "hands": hands}
        if len(hands) == 2 and all(h["grab"] for h in hands):
            d = math.hypot(hands[0]["x"] - hands[1]["x"], hands[0]["y"] - hands[1]["y"])
            self.zoom0 = self.zoom0 or d
            msg["zoom"] = d / max(self.zoom0, 1e-3)
        else:
            self.zoom0 = None
        if hands:
            self.bus.publish("gesture", msg)
        if self.me is not None and t - self.last_look >= LEARN_EVERY_S:  # keep the face print current
            self.last_look = t
            self.face_check(frame)

    def run(self) -> None:
        threading.Thread(target=self.read_commands, daemon=True).start()
        emit({"type": "ready", "enrolled": self.me is not None})
        while True:
            if self.on and self.cap is not None:
                self.step()
            else:
                time.sleep(0.1)

    def read_commands(self) -> None:
        for line in sys.stdin:
            cmd = line.strip()
            if cmd in ("on", "off"):
                self.set_camera(cmd == "on")
            elif cmd == "quit":
                self.set_camera(False)
                os._exit(0)  # from this thread: end the whole process
        self.set_camera(False)  # the daemon went away
        os._exit(0)


def enroll(shots: int = 20) -> int:
    """Learn the user's face: `shots` frames with exactly one face, over about 15 s. Saves one
    normalised face print per shot in vault/models/face/me.npy (numbers, not photos)."""
    import cv2
    det = cv2.FaceDetectorYN.create(str(FACE_DET), "", (W, H))
    frec = cv2.FaceRecognizerSF.create(str(FACE_REC), "")
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, H)
    prints, deadline = [], time.monotonic() + 40
    try:
        while len(prints) < shots and time.monotonic() < deadline:
            ok, frame = cap.read()
            if not ok:
                continue
            _, faces = det.detect(cv2.flip(frame, 1))
            if faces is None or len(faces) != 1:
                continue
            e = frec.feature(frec.alignCrop(cv2.flip(frame, 1), faces[0])).flatten()
            prints.append(e / (np.linalg.norm(e) + 1e-9))
            print(f"  face {len(prints)}/{shots}", flush=True)
            time.sleep(0.6)  # spread the shots: turn your head a little between them
    finally:
        cap.release()
    if prints:
        FACE_PRINT.parent.mkdir(parents=True, exist_ok=True)
        new = np.array(prints, np.float32)
        if FACE_PRINT.exists():  # running setup again adds (e.g. after a big change of look)
            new = np.vstack([np.load(FACE_PRINT), new])[-BASE_MAX:]
        np.save(FACE_PRINT, new)
    return len(prints)


def emit(msg: dict) -> None:
    print(json.dumps(msg), flush=True)


if __name__ == "__main__":
    Vision().run()
