"""Fairlight's Dialogue Matcher (no Qt, no MLT): make a line recorded on another day, mic or room sound like a
reference clip: its tone (the average spectrum, matched in third-octave bands within +-MAX_DB) and its level (the
loudness of the parts where someone speaks). Written as a new WAV the clip then plays (Noise Reduction's way:
denoise.read / write_wav / swap), so Restore Original Sound goes back.

Only the speaking parts are measured (windows within ACTIVE dB of the loudest), so pauses and room noise don't pull
the match."""
from __future__ import annotations

import numpy as np

RATE = 48000
FFT = 4096
HOP = FFT // 2
ACTIVE = 30.0            # dB below the loudest window that still counts as speech
MAX_DB = 12.0            # the tone match never boosts or cuts a band more than this
LOW, HIGH = 50.0, 16000.0


def _bands() -> np.ndarray:
    """Third-octave band edges from LOW to HIGH."""
    n = int(np.ceil(3 * np.log2(HIGH / LOW)))
    return LOW * 2 ** (np.arange(n + 1) / 3)


def _frames(mono: np.ndarray) -> np.ndarray:
    if len(mono) < FFT:
        mono = np.pad(mono, (0, FFT - len(mono)))
    n = 1 + (len(mono) - FFT) // HOP
    idx = np.arange(FFT)[None, :] + HOP * np.arange(n)[:, None]
    return mono[idx] * np.hanning(FFT)[None, :]


def _active(frames: np.ndarray) -> np.ndarray:
    level = 10 * np.log10(np.maximum((frames ** 2).mean(axis=1), 1e-12))
    return level >= level.max() - ACTIVE


def profile(x: np.ndarray) -> dict:
    """What the matcher learns from a clip: band levels (dB) and the speaking parts' RMS level (dB)."""
    x = np.asarray(x, np.float32)
    mono = x.mean(axis=1) if x.ndim == 2 else x
    fr = _frames(mono)
    keep = _active(fr)
    spec = (np.abs(np.fft.rfft(fr[keep], axis=1)) ** 2).mean(axis=0)
    freqs = np.fft.rfftfreq(FFT, 1 / RATE)
    edges = _bands()
    bands = []
    for a, b in zip(edges, edges[1:]):
        sel = (freqs >= a) & (freqs < b)
        bands.append(10 * np.log10(max(float(spec[sel].mean()) if sel.any() else 0.0, 1e-20)))
    rms = 10 * np.log10(max(float((fr[keep] ** 2).mean()) / 0.375, 1e-12))   # / Hann's power
    return {"bands": [round(v, 3) for v in bands], "rms": round(rms, 3)}


def gains(target: dict, reference: dict) -> np.ndarray:
    """Per-band dB changes turning the target's tone into the reference's (level left to `match`)."""
    t, r = np.array(target["bands"]), np.array(reference["bands"])
    d = (r - r.mean()) - (t - t.mean())                        # tone only: the overall level is matched separately
    d = np.convolve(np.pad(d, 1, mode="edge"), [0.25, 0.5, 0.25], "valid")   # no sharp steps between bands
    return np.clip(d, -MAX_DB, MAX_DB)


def match(x: np.ndarray, reference: dict) -> np.ndarray:
    """The clip's sound with the reference's tone and level (same length and channels)."""
    x = np.asarray(x, np.float32)
    two = x.ndim == 2
    xs = x if two else x[:, None]
    g_db = gains(profile(xs), reference)
    edges = _bands()
    centres = np.sqrt(edges[:-1] * edges[1:])
    freqs = np.fft.rfftfreq(FFT, 1 / RATE)
    curve = np.interp(np.log2(np.maximum(freqs, 1.0)), np.log2(centres), g_db)   # flat beyond the end bands
    gain = (10 ** (curve / 20)).astype(np.float32)
    win = np.sqrt(np.hanning(FFT + 1)[:FFT]).astype(np.float32)          # sqrt-Hann in and out: sums to one at 50 %
    n = len(xs)
    pad = np.pad(xs, ((FFT, FFT + HOP), (0, 0)))
    out = np.zeros_like(pad)
    for start in range(0, len(pad) - FFT + 1, HOP):
        seg = pad[start:start + FFT] * win[:, None]
        spec = np.fft.rfft(seg, axis=0) * gain[:, None]
        out[start:start + FFT] += np.fft.irfft(spec, FFT, axis=0).astype(np.float32) * win[:, None]
    y = out[FFT:FFT + n]
    level = reference["rms"] - profile(y)["rms"]
    y = y * np.float32(10 ** (level / 20))
    peak = float(np.abs(y).max()) if len(y) else 0.0
    if peak > 0.99:                                               # never clip: a little quieter instead
        y = y * np.float32(0.99 / peak)
    return y if two else y[:, 0]
