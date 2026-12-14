"""Resolve's Deflicker (no Qt): evens out a shot's brightness from frame to frame, as the Dialogue Leveler evens out
sound. FFmpeg's own deflicker needs frames queued ahead and fails through MLT 7.22 ("Unexpected return format"), so
PR7-VE measures each frame's mean brightness itself (small pictures read through MLT, cached per file) and build.py
plays the correction with MLT's `brightness` filter, its level keyed on every frame that needs it."""
from __future__ import annotations

import os

from . import leveler, speed

SIZE = (32, 18)               # frames are read this small: only their mean brightness is wanted
GAIN = (0.5, 2.0)             # a frame is never darkened or brightened past these
DARK = 0.02                   # frames darker than this (fades to black) are left alone
MEANS: dict = {}              # (path, size, mtime, frames per second) -> `brightness`


def brightness(engine, path: str) -> list[float]:
    """The file's mean brightness (Rec. 709 luma of the frame, 0..1) per frame at the engine's rate."""
    src = engine.media(path)
    try:
        src["audio_index"] = -1
        out = []
        for n in range(src.length):
            data = src.picture(n, *SIZE).rgba
            r, g, b = (sum(data[i::4]) for i in range(3))
            out.append((0.2126 * r + 0.7152 * g + 0.0722 * b) / (255 * (len(data) // 4 or 1)))
        return out
    finally:
        src.close()


def cached(engine, path: str) -> list[float]:
    st = os.stat(path)
    key = (str(path), st.st_size, st.st_mtime_ns, round(engine.fps, 6))
    if key not in MEANS:
        MEANS[key] = brightness(engine, path)
    return MEANS[key]


def source_frames(clip) -> list[int]:
    """The source frame each clip frame shows (retimed clips read their source frames)."""
    return [int(round(speed.source_at(clip, clip.src_in + rel) if speed.retimed(clip) else clip.src_in + rel))
            for rel in range(clip.frames)]


def clip_means(clip, means: list[float]) -> list[float]:
    """The clip's brightness per clip frame (retimed clips read their source frames)."""
    return [means[i] if 0 <= i < len(means) else 0.0 for i in source_frames(clip)]


def gains(values: list[float], e: dict) -> list[float]:
    """Each frame's brightness level: the running mean over Smooth frames / its own, Strength of the way."""
    half = int(e["smooth"]) // 2
    target = leveler._average(values, half)
    k = e["strength"] / 100
    out = []
    for v, t in zip(values, target):
        g = t / v if v > DARK and t > DARK else 1.0
        g = min(GAIN[1], max(GAIN[0], g))
        out.append(1 + k * (g - 1))
    return out


def level(g: list[float], head: int = 0) -> str | None:
    """MLT brightness `level` keys from the clip's playlist start (`head` frames before the clip); None when nothing
    changes."""
    if not g or all(abs(x - 1) < 1e-3 for x in g):
        return None
    return ";".join(f"{f + head}={v:.4f}" for f, v in enumerate(g))
