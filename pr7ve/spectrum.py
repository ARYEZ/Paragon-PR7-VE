"""Fairlight's EQ analyser, no Qt, no MLT: the level of what plays in third-octave bands, shown behind the EQ curve.

`bands` reads one played frame's 16-bit stereo samples (left and right averaged), windowed (Hann) and through an FFT,
and adds up the power in each third-octave band from 20 Hz to 20 kHz (the bands of ISO 266). A full-scale sine reads
0 dB in its band (Parseval: band power = 2 sum |X|^2 / (N sum w^2) = the band's mean square; a sine of amplitude A
has A^2 / 2). A band narrower than the FFT's steps (a frame at 25 fps is 1920 samples: 25 Hz steps) takes the
nearest step's level, so the lowest bands are rough, as any short analyser's are. `Bars` eases them as meters fall."""
import numpy as np

CENTRES = tuple(round(1000 * 2 ** (n / 3), 1) for n in range(-17, 14))    # 20 Hz .. 20 kHz, 31 bands
FLOOR = -90.0           # silence reads this
FALL_DB = 3.0           # Bars: how far a band may fall a frame (rises are at once)


def edges(centre: float) -> tuple[float, float]:
    return centre / 2 ** (1 / 6), centre * 2 ** (1 / 6)


def bands(pcm, rate: int = 48000, channels: int = 2) -> list[float] | None:
    """Each third-octave band's level in dBFS (sine full scale = 0), or None when the frame is silent."""
    s = np.frombuffer(pcm, np.int16) if isinstance(pcm, (bytes, bytearray, memoryview)) else np.asarray(pcm)
    if channels < 1 or s.size < channels * 64:
        return None
    s = s[: s.size // channels * channels].reshape(-1, channels).astype(np.float64).mean(axis=1) / 32768.0
    if not np.any(s):
        return None
    n = s.size
    w = np.hanning(n)
    spec = np.abs(np.fft.rfft(s * w)) ** 2 * 2 / (n * float((w * w).sum()))
    spec[0] /= 2
    freqs = np.fft.rfftfreq(n, 1 / rate)
    out = []
    for c in CENTRES:
        lo, hi = edges(c)
        inside = (freqs >= lo) & (freqs < hi)
        power = float(spec[inside].sum()) if inside.any() else float(spec[int(np.argmin(np.abs(freqs - c)))])
        out.append(max(FLOOR, 10 * np.log10(max(power * 2, 1e-12))))
    return out


class Bars:
    """What the analyser shows: each band jumps up to a louder reading and falls FALL_DB a frame."""

    def __init__(self):
        self.levels: list[float] | None = None

    def update(self, reading: list[float] | None) -> list[float] | None:
        if reading is None:
            if self.levels is not None:
                self.levels = [max(FLOOR, v - FALL_DB) for v in self.levels]
                if all(v <= FLOOR for v in self.levels):
                    self.levels = None
            return self.levels
        if self.levels is None:
            self.levels = list(reading)
        else:
            self.levels = [max(r, v - FALL_DB) for r, v in zip(reading, self.levels)]
        return self.levels

    def clear(self):
        self.levels = None
