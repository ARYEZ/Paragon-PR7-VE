"""Fairlight's Oscillator (no Qt, no MLT): line-up and test signals written as a stereo WAV that goes on an audio
track like any recording: a sine TONE (1 kHz at -18 dBFS = EBU line-up by default), WHITE or PINK noise at the same RMS
level, or a BEEP (the tone for BEEP_ON of every second: "2-pop" style counting)."""
from __future__ import annotations

import numpy as np

RATE = 48000
KINDS = {"tone": "Tone", "white": "White Noise", "pink": "Pink Noise", "beep": "Beep"}
BEEP_ON = 0.1                 # s of tone at the start of every second


def signal(kind: str, seconds: float, freq: float = 1000.0, level: float = -18.0, seed: int = 7) -> np.ndarray:
    """(samples, 2) float32. `level` is dBFS RMS (a sine's peak is 3 dB above it)."""
    if kind not in KINDS:
        raise ValueError(kind)
    if not 20.0 <= freq <= 20000.0:
        raise ValueError("The frequency has to be 20 Hz to 20 kHz.")
    if not -60.0 <= level <= 0.0:
        raise ValueError("The level has to be -60 to 0 dBFS.")
    n = max(1, int(round(seconds * RATE)))
    rms = 10 ** (level / 20)
    t = np.arange(n) / RATE
    if kind in ("tone", "beep"):
        x = np.sqrt(2) * rms * np.sin(2 * np.pi * freq * t)
        if kind == "beep":
            x = x * ((t % 1.0) < BEEP_ON)
    else:
        rng = np.random.default_rng(seed)
        w = rng.standard_normal(n)
        if kind == "pink":                 # -3 dB / octave: white noise shaped by 1/sqrt(f)
            spec = np.fft.rfft(w)
            f = np.fft.rfftfreq(n, 1 / RATE)
            spec[1:] /= np.sqrt(f[1:] / f[1])
            spec[0] = 0
            w = np.fft.irfft(spec, n)
        x = w / max(np.sqrt((w ** 2).mean()), 1e-12) * rms
        x = np.clip(x, -1, 1)
    x = x.astype(np.float32)
    return np.stack([x, x], axis=1)


def name(kind: str, freq: float, level: float) -> str:
    what = f"{freq:g} Hz Tone" if kind == "tone" else f"{freq:g} Hz Beep" if kind == "beep" else KINDS[kind]
    return f"Oscillator {what} {level:g} dBFS.wav"
