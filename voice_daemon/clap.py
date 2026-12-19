"""Double-clap detector, DSP only (PRD FR-1 stage 1).

1.5-5 kHz bandpass, then a sharp transient well above an adaptive noise floor that dies away
within ~50 ms (speech syllables don't); two of them 120-700 ms apart is a double clap. Claps are
loud up there; voices and desk knocks mostly sit lower and get filtered out.
shortcut: no YAMNet check; add stage 2 if real-room testing shows false triggers.
"""
from collections import deque

import numpy as np
from scipy.signal import butter, sosfilt, sosfilt_zi

SR = 16000
HOP = 160  # 10 ms
DECAY_MS, DECAY_RATIO = 50, 4.0  # a clap must fall to 1/4 of its peak within 50 ms
QUIET_MS, QUIET_RATIO = 100, 3.0  # ...and start from 100 ms of near-silence


class ClapDetector:
    # Calibrated on the user's USB headset mic (1.5-5 kHz levels): claps 0.012-0.046, own speech
    # up to 0.006, synthetic desk knock 0.002; pairs 340-530 ms apart.
    def __init__(self, ratio: float = 10.0, min_level: float = 0.008,
                 gap_ms: tuple[int, int] = (120, 700)) -> None:
        self.sos = butter(4, [1500, 5000], btype="bandpass", fs=SR, output="sos")
        self.zi = sosfilt_zi(self.sos) * 0.0
        self.floor = 1e-3
        self.ratio, self.min_level, self.gap = ratio, min_level, gap_ms
        self.t_ms = 0
        self.last_clap = -10_000
        self.peak = None  # (start_ms, peak_level) of a transient being checked for decay
        self.recent: deque[float] = deque([0.0] * (QUIET_MS // 10), maxlen=QUIET_MS // 10)

    def _clap(self) -> bool:
        gap = self.t_ms - self.last_clap
        if self.gap[0] <= gap <= self.gap[1]:
            self.last_clap = -10_000
            return True
        self.last_clap = self.t_ms
        return False

    def process(self, frame_int16: np.ndarray) -> bool:
        x, self.zi = sosfilt(self.sos, frame_int16.astype(np.float32) / 32768, zi=self.zi)
        fired = False
        for i in range(0, len(x) - HOP + 1, HOP):
            level = float(np.sqrt(np.mean(x[i:i + HOP] ** 2)))
            self.t_ms += 10
            if self.peak is not None:
                start, top = self.peak
                top = max(top, level)
                if level < top / DECAY_RATIO:  # died away fast: a clap
                    self.peak = None
                    fired = self._clap() or fired
                elif self.t_ms - start > DECAY_MS:  # still loud: speech or music, not a clap
                    self.peak, self.last_clap = None, -10_000
                else:
                    self.peak = (start, top)
            elif level > max(self.floor * self.ratio, self.min_level):
                # Claps come out of quiet; consonants sit between vowels.
                # Skip the last 20 ms: a clap's attack can straddle two hops.
                if max(list(self.recent)[:-2]) < max(self.floor * QUIET_RATIO, self.min_level / 4):
                    self.peak = (self.t_ms, level)
                else:
                    self.last_clap = -10_000
            else:
                self.floor = 0.995 * self.floor + 0.005 * level  # slow: claps barely move it
            self.recent.append(level)
        return fired
