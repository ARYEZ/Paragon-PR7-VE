"""Resolve's window tracker (COLOR page): follows what's inside a power window from frame to frame (no Qt, no MLT).

Pan only (Resolve's Pan / Tilt): a patch of grey picture around the window's centre is looked for in the next frame
within SEARCH of where it was (sum of squared differences over every shift, a parabola through the best one for the
part pixel), and the patch is taken again from each new frame, so slow changes of light and shape are followed. The
result is the window's offset per frame, in frame fractions, as nodes.set_track stores it."""

from __future__ import annotations

import numpy as np

PATCH_MIN, PATCH_MAX = 8, 48        # the patch's half size in pixels of the frames read (the window's size, clamped)
WIDTH = 320                         # frames are read this wide (the project's shape)
SEARCH = 12                         # how far (pixels) the patch may move between two frames


def grey(rgba: bytes, width: int, height: int) -> np.ndarray:
    """An RGBA frame as Rec. 709 luma, float32 (h, w)."""
    a = np.frombuffer(rgba, np.uint8).reshape(height, width, 4)[..., :3].astype(np.float32)
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def _half(window: dict, width: int, height: int) -> tuple[int, int]:
    pointed = window["shape"] in ("polygon", "curve")
    hw = int(round(window["w"] * height / 2)) if not pointed else PATCH_MAX // 2
    hh = int(round(window["h"] * height / 2)) if not pointed else PATCH_MAX // 2
    return max(PATCH_MIN, min(PATCH_MAX, hw)), max(PATCH_MIN, min(PATCH_MAX, hh))


def _centre(window: dict) -> tuple[float, float]:
    if window["shape"] in ("polygon", "curve") and window["points"]:
        xs, ys = zip(*window["points"])
        return sum(xs) / len(xs), sum(ys) / len(ys)
    return window["x"], window["y"]


def _peak(c: np.ndarray, i: int) -> float:
    """The parabola's lowest point through c[i - 1], c[i], c[i + 1] (a part-pixel shift)."""
    if 0 < i < len(c) - 1:
        d = c[i - 1] - 2 * c[i] + c[i + 1]
        if d > 1e-9:
            return float(np.clip((c[i - 1] - c[i + 1]) / (2 * d), -0.5, 0.5))
    return 0.0


def step(prev: np.ndarray, nxt: np.ndarray, cx: float, cy: float, hw: int, hh: int) -> tuple[float, float] | None:
    """Where the patch around (cx, cy) in `prev` is in `nxt` (pixels), or None when it has left the picture."""
    h, w = prev.shape
    x0, y0 = int(round(cx)) - hw, int(round(cy)) - hh
    if x0 < 0 or y0 < 0 or x0 + 2 * hw >= w or y0 + 2 * hh >= h:
        return None
    patch = prev[y0:y0 + 2 * hh + 1, x0:x0 + 2 * hw + 1]
    sx0, sy0 = max(0, x0 - SEARCH), max(0, y0 - SEARCH)
    sx1, sy1 = min(w, x0 + 2 * hw + 1 + SEARCH), min(h, y0 + 2 * hh + 1 + SEARCH)
    area = nxt[sy0:sy1, sx0:sx1]
    if area.shape[0] < patch.shape[0] or area.shape[1] < patch.shape[1]:
        return None
    views = np.lib.stride_tricks.sliding_window_view(area, patch.shape)
    cost = ((views - views.mean(axis=(2, 3), keepdims=True)) - (patch - patch.mean())) ** 2
    cost = cost.sum(axis=(2, 3))                       # brightness changes don't move it: each patch's mean is taken off
    j, i = np.unravel_index(int(np.argmin(cost)), cost.shape)
    fx = i + _peak(cost[j, :], i)
    fy = j + _peak(cost[:, i], j)
    return cx + (sx0 + fx - x0), cy + (sy0 + fy - y0)


def track(read, window: dict, start: int, end: int, base: tuple[float, float], stop=None, progress=None) -> dict:
    """Follow the window from clip frame `start` to `end` (either way). `read(frame)` -> (h, w) grey picture of the
    clip, ungraded; `base` = the window's tracked offset at `start`. Returns {frame: (dx, dy)} for every frame reached
    (`start` included); tracking stops early when the patch leaves the picture or `stop` is set."""
    first = read(start)
    h, w = first.shape
    cx0, cy0 = _centre(window)
    cx, cy = (cx0 + base[0]) * w, (cy0 + base[1]) * h
    hw, hh = _half(window, w, h)
    out = {start: tuple(base)}
    way = 1 if end >= start else -1
    prev = first
    total = abs(end - start)
    for n, f in enumerate(range(start + way, end + way, way), 1):
        if stop is not None and stop.is_set():
            break
        nxt = read(f)
        found = step(prev, nxt, cx, cy, hw, hh)
        if found is None:
            break
        cx, cy = found
        out[f] = (cx / w - cx0, cy / h - cy0)
        prev = nxt
        if progress is not None:
            progress(n, total)
    return out
