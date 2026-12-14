"""Resolve FX Color Stabilizer (no Qt): evens out a shot's colour and brightness from frame to frame (auto white
balance or exposure hunting, a light changing as clouds pass), as Deflicker evens out brightness alone. Each frame's
mean red, green and blue are measured (small pictures read through MLT, cached per file); build.py plays the
correction with MLT's `lift_gamma_gain` filter, its gain_r / gain_g / gain_b keyed on every frame."""
from __future__ import annotations

import os

from . import deflicker, leveler

SIZE = deflicker.SIZE         # frames are read this small: only their mean colour is wanted
GAIN = (0.5, 2.0)             # a channel is never darkened or brightened past these
DARK = 0.02                   # channels darker than this (fades to black) are left alone
MEANS: dict = {}              # (path, size, mtime, frames per second) -> `colours`


def colours(engine, path: str) -> list[tuple[float, float, float]]:
    """The file's mean (red, green, blue), 0..1, per frame at the engine's rate."""
    src = engine.media(path)
    try:
        src["audio_index"] = -1
        out = []
        for n in range(src.length):
            data = src.picture(n, *SIZE).rgba
            count = 255 * (len(data) // 4 or 1)
            out.append(tuple(sum(data[i::4]) / count for i in range(3)))
        return out
    finally:
        src.close()


def cached(engine, path: str) -> list[tuple[float, float, float]]:
    st = os.stat(path)
    key = (str(path), st.st_size, st.st_mtime_ns, round(engine.fps, 6))
    if key not in MEANS:
        MEANS[key] = colours(engine, path)
    return MEANS[key]


def gains(values: list[tuple[float, float, float]], e: dict) -> list[tuple[float, float, float]]:
    """Each frame's gain per channel: the channel's running mean over Smooth frames / its own, Strength of the way.
    Brightness off: the three gains share one factor so the frame's luma is left as it was (only the colour moves)."""
    half = int(e["smooth"]) // 2
    k = e["strength"] / 100
    per = []
    for ch in range(3):
        own = [v[ch] for v in values]
        target = leveler._average(own, half)
        per.append([min(GAIN[1], max(GAIN[0], t / v)) if v > DARK and t > DARK else 1.0 for v, t in zip(own, target)])
    out = []
    for i, v in enumerate(values):
        g = [per[ch][i] for ch in range(3)]
        if not e.get("brightness", 1.0):
            luma = 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
            after = 0.2126 * v[0] * g[0] + 0.7152 * v[1] * g[1] + 0.0722 * v[2] * g[2]
            if after > 1e-6:
                g = [x * luma / after for x in g]
        out.append(tuple(1 + k * (x - 1) for x in g))
    return out


def keys(g: list[tuple[float, float, float]], head: int = 0) -> dict | None:
    """lift_gamma_gain's gain_r / gain_g / gain_b keys from the clip's playlist start; None when nothing changes."""
    if not g or all(abs(x - 1) < 1e-3 for t in g for x in t):
        return None
    return {f"gain_{c}": ";".join(f"{f + head}={t[i]:.4f}" for f, t in enumerate(g)) for i, c in enumerate("rgb")}
