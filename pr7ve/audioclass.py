"""Resolve 20's audio classification (pool menu Classify Audio), no Qt, no MLT: each sound file sorted as
dialogue, music or effects, kept in its metadata ("audio_class") so smart bins can gather them.

Resolve uses a trained model; this one measures the sound (16 kHz mono, transcribe.read_sound):
- the 25 ms windows' levels: speech pauses between words and phrases, so many windows sit far below the loud ones
  (`pause_share`), and its level rises and falls at the rate of syllables, 2-8 a second (`syllable_share`, the share
  of the envelope's swing in that band);
- how noise-like the spectrum is (`flatness`, geometric over arithmetic mean of the power, median over loud windows):
  voices and instruments have pitched harmonics (low), rain, wind, crowds, hits and engines don't (high).
Dialogue = pauses + syllable rhythm + pitched; music = pitched with few pauses; the rest effects. Silence: no class.
It reads a mix by its main part, as Resolve does: dialogue over music counts as dialogue."""
from __future__ import annotations

import numpy as np

from . import metadata
from .project import EditError, Project

RATE = 16000
WIN = 400                    # 25 ms
HOP = 160                    # 10 ms: envelope at 100 Hz
SILENT_DB = -50.0            # loudest windows under this: silence
PAUSE_DB = 25.0              # a window this far under the loud level (90th percentile) is a pause
CLASSES = {"dialogue": "Dialogue", "music": "Music", "effects": "Effects"}
KEY = "audio_class"
# thresholds (found on the test sounds and on speech / music / noise from ffmpeg's generators)
FLAT_PITCHED = 0.25          # median flatness under this: pitched sound (voices, instruments)
PAUSES_SPEECH = 0.18         # at least this share of pauses ...
SYLLABLES_SPEECH = 0.35      # ... and this share of the envelope's swing at 2-8 Hz: speech
MIN_SECONDS = 1.0


def _windows(x: np.ndarray) -> np.ndarray:
    n = 1 + (len(x) - WIN) // HOP
    idx = np.arange(WIN)[None, :] + HOP * np.arange(n)[:, None]
    return x[idx]


def features(samples) -> dict | None:
    """{level (dBFS of the loud windows), pause_share, syllable_share, flatness}; None for silence."""
    x = np.asarray(samples, dtype=np.float64)
    if len(x) < RATE * MIN_SECONDS:
        raise EditError("The sound is too short to classify (at least a second is needed).")
    w = _windows(x)
    rms = np.sqrt(np.mean(w * w, axis=1)) + 1e-12
    db = 20 * np.log10(rms)
    loud = float(np.percentile(db, 90))
    if loud < SILENT_DB:
        return None
    pause_share = float(np.mean(db < loud - PAUSE_DB))
    env = rms - rms.mean()                                    # the envelope's swing, per 10 ms
    spec = np.abs(np.fft.rfft(env * np.hanning(len(env)))) ** 2
    freqs = np.fft.rfftfreq(len(env), HOP / RATE)
    swing = spec[(freqs >= 0.5) & (freqs <= 20)].sum()
    syllable_share = float(spec[(freqs >= 2) & (freqs <= 8)].sum() / swing) if swing > 0 else 0.0
    keep = db > loud - 15                                       # the loud windows: pauses say nothing of the tone
    power = np.abs(np.fft.rfft(w[keep] * np.hanning(WIN), axis=1)) ** 2 + 1e-12
    flat = np.exp(np.mean(np.log(power), axis=1)) / np.mean(power, axis=1)
    return {"level": loud, "pause_share": pause_share, "syllable_share": syllable_share,
            "flatness": float(np.median(flat))}


def classify(samples) -> str | None:
    f = features(samples)
    if f is None:
        return None
    pitched = f["flatness"] < FLAT_PITCHED
    if pitched and f["pause_share"] >= PAUSES_SPEECH and f["syllable_share"] >= SYLLABLES_SPEECH:
        return "dialogue"
    if pitched:
        return "music"
    return "effects"


def candidates(p: Project, ids) -> list:
    """The chosen pool items that are sound files (or subclips of them); EditError when none is."""
    out = [p.media[i] for i in ids if i in p.media and p.media[i].kind in ("file", "subclip")
           and p.media[i].audio and not p.media[i].still and p.media[i].kind not in metadata.NO_META]
    if not out:
        raise EditError("Choose clips with sound in the media pool to classify them.")
    return out


def store(p: Project, found: dict) -> int:
    """{media id: class | None} into each media's metadata; None clears it. Returns how many changed."""
    n = 0
    for mid, cls in found.items():
        m = p.media.get(mid)
        if m is None:
            continue
        if cls is None:
            if m.meta.pop(KEY, None) is not None:
                n += 1
        elif m.meta.get(KEY) != cls:
            m.meta[KEY] = cls
            n += 1
    return n


def label(m) -> str:
    return CLASSES.get(m.meta.get(KEY, ""), "")
