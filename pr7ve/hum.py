"""Fairlight's De-Hummer, no Qt, no MLT.

Mains hum is a steady tone at the power line's frequency (50 Hz in Europe, 60 Hz in the Americas) and its multiples,
picked up by cables and cheap gear. Narrow notches at those frequencies take it out and leave the rest of the sound:
the sound is split into long windows (N samples: about 3 Hz a frequency step at 48 kHz, so a notch is a few Hz wide
and a voice's own harmonics near it barely change), each harmonic's few steps are turned down by AMOUNT, and the
windows are put back together (overlap-add).

As Noise Reduction (denoise.py), it's a processing step: the clip's sound is written as a new WAV and the clip plays
it; Restore Original Sound goes back."""
from __future__ import annotations

from pathlib import Path

import numpy as np

RATE = 48000
N = 16384                # ~2.9 Hz a step
HOP = N // 4
WIDTH = 1.5              # steps either side of a harmonic that are turned down (the hum's own drift)
BASES = (50.0, 60.0)
CHUNK = 64


def _bins(base: float, harmonics: int) -> list[int]:
    out = []
    step = RATE / N
    for k in range(1, harmonics + 1):
        f = base * k
        if f >= RATE / 2:
            break
        c = f / step
        out.extend(range(max(1, int(np.floor(c - WIDTH))), int(np.ceil(c + WIDTH)) + 1))
    return sorted(set(out))


def detect(x: np.ndarray, harmonics: int = 4) -> float:
    """50 or 60: whichever's harmonics hold more energy, measured against their neighbours."""
    x = np.asarray(x, np.float32)
    if x.ndim == 2:
        x = x.mean(1)
    seg = x[:RATE * 10] if len(x) > N else np.pad(x, (0, N - len(x)))
    k = max(1, (len(seg) - N) // HOP + 1)
    win = np.hanning(N).astype(np.float32)
    power = np.zeros(N // 2 + 1)
    for i in range(min(k, 40)):
        power += np.abs(np.fft.rfft(seg[i * HOP:i * HOP + N] * win)) ** 2
    def score(base):
        s = 0.0
        for b in _bins(base, harmonics):
            s += power[b] / (np.median(power[max(1, b - 40):b + 40]) + 1e-12)
        return s
    return max(BASES, key=score)


def remove(x: np.ndarray, base: float, harmonics: int, amount_db: float, progress=None, stop=None):
    """One channel with the hum's harmonics turned down by amount_db (float32, the same length); None when
    stopped."""
    x = np.asarray(x, np.float32)
    if amount_db <= 0 or len(x) == 0:
        return x.copy()
    gain = np.ones(N // 2 + 1, np.float32)
    gain[_bins(base, harmonics)] = 10 ** (-amount_db / 20)
    win = np.hanning(N).astype(np.float32)
    pad = np.pad(x, (N, N))
    total = (len(pad) - N) // HOP + 1
    out = np.zeros(len(pad) + N, np.float32)
    norm = np.zeros(len(pad) + N, np.float32)
    for first in range(0, total, CHUNK):
        if stop is not None and stop.is_set():
            return None
        count = min(CHUNK, total - first)
        idx = (first + np.arange(count))[:, None] * HOP + np.arange(N)[None, :]
        frames = np.fft.irfft(np.fft.rfft(pad[idx] * win, axis=1) * gain, n=N, axis=1).astype(np.float32) * win
        for k in range(count):
            s = (first + k) * HOP
            out[s:s + N] += frames[k]
            norm[s:s + N] += win * win
        if progress is not None:
            progress(first + count, total)
    return (out / np.maximum(norm, 1e-3))[N:N + len(x)]


def remove_stereo(x: np.ndarray, base: float, harmonics: int, amount_db: float, progress=None, stop=None):
    x = np.asarray(x, np.float32)
    if x.ndim == 1:
        return remove(x, base, harmonics, amount_db, progress, stop)
    chans = []
    for c in range(x.shape[1]):
        step = (lambda d, t, c=c: progress(c * t + d, x.shape[1] * t)) if progress else None
        y = remove(x[:, c], base, harmonics, amount_db, step, stop)
        if y is None:
            return None
        chans.append(y)
    return np.stack(chans, 1)


def out_path(folder, name: str) -> Path:
    folder = Path(folder)
    stem = f"{Path(name).stem} (hum removed)"
    out, n = folder / (stem + ".wav"), 2
    while out.exists():
        out, n = folder / f"{stem} {n}.wav", n + 1
    return out
