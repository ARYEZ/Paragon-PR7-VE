"""Fairlight's phase meter, no Qt, no MLT: how alike the left and right channels of what plays are.

The correlation of the two channels runs from +1 (both the same: mono, safe) through 0 (unrelated: wide stereo, or
one side silent) to -1 (one is the other upside down: the sound cancels when a phone or a TV plays it in mono).
Resolve shows it as a needle under the main meters; a needle that keeps going left of the middle is a wiring or
polarity fault (a microphone's cable, a channel inverted by mistake).

`correlation` reads one played frame's 16-bit stereo samples; `Needle` eases the reading as a meter's ballistics
do (a frame's value alone jumps about), and lets it fall back to the middle when the sound stops."""
import numpy as np

QUIET = 1e-4            # mean square (full scale 1) under which a frame counts as silence: no reading
RISE = 0.35             # how far the needle moves towards a new reading each frame
FALL_S = 0.6            # silence or stop: back to the middle within this many seconds


def correlation(pcm, channels: int = 2) -> float | None:
    """The left / right correlation of interleaved 16-bit samples (bytes or an int16 array), or None for silence or
    a frame that isn't stereo."""
    if channels != 2:
        return None
    s = np.frombuffer(pcm, np.int16) if isinstance(pcm, (bytes, bytearray, memoryview)) else np.asarray(pcm)
    if s.size < 4:
        return None
    s = s[: s.size // 2 * 2].reshape(-1, 2).astype(np.float64) / 32768.0
    left, right = s[:, 0], s[:, 1]
    ll, rr = float(np.mean(left * left)), float(np.mean(right * right))
    if ll + rr < QUIET:
        return None
    if ll < QUIET * 1e-3 or rr < QUIET * 1e-3:
        return 0.0                                       # one side silent: nothing in common (Resolve shows 0)
    return max(-1.0, min(1.0, float(np.mean(left * right)) / (ll * rr) ** 0.5))


class Needle:
    """The shown value: eased towards each reading, back to 0 over FALL_S once readings stop."""

    def __init__(self):
        self.value = 0.0
        self.live = False

    def update(self, reading: float | None, seconds: float = 1 / 25) -> float:
        if reading is None:
            step = seconds / FALL_S
            self.value = 0.0 if abs(self.value) <= step else self.value - step * (1 if self.value > 0 else -1)
            self.live = False
        else:
            self.value += (reading - self.value) * RISE
            self.live = True
        return self.value

    def reset(self):
        self.value, self.live = 0.0, False
