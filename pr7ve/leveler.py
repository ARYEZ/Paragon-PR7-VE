"""Dialogue Leveler (Resolve's Fairlight FX "Dialogue Leveler"): quiet words are brought up and loud ones down towards
one level; no Qt, no MLT.

FFmpeg's levelers (dynaudnorm, speechnorm) buffer several frames and fail through MLT 7.22 ("Unexpected return
format"), so this works the way Ducking does: the clip's file peak per frame (the pool analyser's peaks, else
`build.envelope`) times the clip's own level gives its loudness; a window of WINDOW_S seconds averages it; the gain
that brings that to TARGET (clamped by Max boost / Max cut; none below the silence floor, so the hiss between words
isn't pulled up) is smoothed over Smoothing ms and played as the clip's keyframed `volume` (dB) after its other gain.
"""
from __future__ import annotations

import math

from . import audio, speed

WINDOW_S = 0.4              # seconds of sound one loudness reading averages
FLOOR_DB = -96.0


def loudness(clip, envelope: list[float]) -> list[float]:
    """The clip's level per clip frame, in dBFS, from the file's peaks (retimed clips read their source frames)."""
    out = []
    for rel in range(clip.frames):
        src = speed.source_at(clip, clip.src_in + rel) if speed.retimed(clip) else clip.src_in + rel
        i = int(round(src))
        v = envelope[i] if 0 <= i < len(envelope) else 0.0
        v *= 10 ** (audio.level_at(clip, rel) / 20)
        out.append(20 * math.log10(v) if v > 0 else FLOOR_DB)
    return out


def _average(values: list[float], half: int) -> list[float]:
    """Each value's mean over +-half neighbours (a running sum)."""
    n = len(values)
    if half <= 0 or n == 0:
        return list(values)
    sums = [0.0]
    for v in values:
        sums.append(sums[-1] + v)
    return [(sums[min(n, i + half + 1)] - sums[max(0, i - half)]) / (min(n, i + half + 1) - max(0, i - half))
            for i in range(n)]


def gains(levels_db: list[float], fps: float, e: dict) -> list[float]:
    """The leveler's gain per clip frame in dB: towards `target`, at most +boost / -cut, 0 under the floor, smoothed."""
    if not levels_db:
        return []
    lin = [10 ** (d / 20) for d in levels_db]
    win = _average(lin, max(1, int(round(WINDOW_S * fps / 2))))
    target, boost, cut, floor = float(e["target"]), float(e["boost"]), float(e["cut"]), float(e["floor"])
    raw = []
    for v in win:
        db = 20 * math.log10(v) if v > 0 else FLOOR_DB
        raw.append(0.0 if db < floor else max(-cut, min(boost, target - db)))
    return _average(raw, int(round(float(e["smooth"]) / 1000 * fps / 2)))


def level(g: list[float], head: int = 0) -> str | None:
    """MLT volume `level` keys (counted from the clip's playlist start, `head` frames before the clip); None when the
    leveler changes nothing."""
    if not g or all(abs(x) < 1e-3 for x in g):
        return None
    keys = [0]
    for f in range(1, len(g) - 1):
        if abs((g[f] - g[f - 1]) - (g[f + 1] - g[f])) > 1e-3:
            keys.append(f)
    keys.append(len(g) - 1)
    return ";".join(f"{f + head}={g[f]:.3f}" for f in sorted(set(keys)))


def curve(clip, envelope: list[float] | None, fps: float, e: dict, head: int = 0) -> str | None:
    if not envelope:
        return None
    return level(gains(loudness(clip, envelope), fps, e), head)
