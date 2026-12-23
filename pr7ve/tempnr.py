"""Resolve's Temporal Noise Reduction (the COLOR page's Motion Effects), no Qt, no MLT.

Sensor noise changes every frame while the picture doesn't, so each frame is averaged with its neighbours moved onto
it along the measured motion (optflow.py). A neighbour counts per pixel only as far as it agrees with the frame
(weight exp(-(difference / threshold)^2), the difference averaged over a small square so grain alone isn't change), so moving edges and things that change don't smear: the frame itself always
has weight 1. Blend mixes the result back with the original.

It needs the frames either side, so (like Dirt Removal) the clip's footage is rendered once beside the media and the
clip plays that: dirt.py's `plan`, `swap` and `restore` are shared, so Restore Original Footage undoes either."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import dirt, optflow

FRAMES = (1, 2, 3)       # neighbours each side, as Resolve's Frames 1..5 (0 = off is no render at all)
CRF = dirt.CRF
LO, HI = 0.01, 0.20       # Threshold 0..100 -> the difference (share of full scale) where a neighbour counts e^-1


BOX = 2                   # the difference is averaged over (2 BOX + 1)^2 pixels before it's judged


def _box(a: np.ndarray, r: int) -> np.ndarray:
    """a's mean over a (2r + 1) square (edges held), by summed-area table."""
    p = np.pad(a, r, mode="edge").astype(np.float64)
    s = np.pad(p.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    k = 2 * r + 1
    h, w = a.shape
    return ((s[k:k + h, k:k + w] - s[:h, k:k + w] - s[k:k + h, :w] + s[:h, :w]) / (k * k)).astype(np.float32)


def threshold(value: float) -> float:
    v = max(0.0, min(100.0, value)) / 100
    return LO + (HI - LO) * v


def clean(cur: np.ndarray, others: list[np.ndarray], thresh: float = 30.0, blend: float = 0.0) -> np.ndarray:
    """cur (RGBA uint8) averaged with `others` (its neighbours, same size) moved onto it where they agree."""
    c = cur.astype(np.float32)
    g = optflow.grey(cur)
    t = threshold(thresh) * 255
    total = c[..., :3].copy()
    weight = np.ones(c.shape[:2], np.float32)
    for other in others:
        f = optflow.flow(g, optflow.grey(other))
        moved = optflow.sample(other.astype(np.float32), f[..., 0], f[..., 1])[..., :3]
        diff = _box(np.abs(moved - c[..., :3]).mean(-1), BOX)   # averaged: noise alone doesn't look like change
        w = np.exp(-(diff / t) ** 2)
        total += moved * w[..., None]
        weight += w
    out = c.copy()
    out[..., :3] = total / weight[..., None]
    b = max(0.0, min(100.0, blend)) / 100
    out[..., :3] = out[..., :3] * (1 - b) + c[..., :3] * b
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def out_path(folder, name: str) -> Path:
    folder = Path(folder)
    stem = f"{Path(name).stem} Noise Reduced"
    out, n = folder / (stem + ".mp4"), 2
    while out.exists():
        out, n = folder / f"{stem} {n}.mp4", n + 1
    return out


def render(read, first: int, last: int, top: int, write, values: dict, progress=None, stop=None):
    """Frames first..last cleaned (`read(i)` -> RGBA for 0..top; neighbours past the file's ends left out;
    `write(n, frame)` from 0). values {frames, threshold, blend}. Returns the frames written, or None when stopped."""
    n_side = int(values.get("frames", 2))
    cache: dict[int, np.ndarray] = {}

    def frame(i):
        if i not in cache:
            for k in [k for k in cache if k < i - n_side]:
                cache.pop(k)
            cache[i] = read(i)
        return cache[i]

    for n, i in enumerate(range(first, last + 1)):
        if stop is not None and stop.is_set():
            return None
        others = [frame(k) for k in range(i - n_side, i + n_side + 1) if k != i and 0 <= k <= top]
        write(n, clean(frame(i), others, values.get("threshold", 30.0), values.get("blend", 0.0)))
        if progress:
            progress(n + 1, last - first + 1)
    return last - first + 1
