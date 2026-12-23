"""Fairlight's transient detection (no Qt, no MLT): where sounds start in an audio clip (a drum hit, a word, a door).
Timeline > Detect Transients marks them on the clip as orange clip markers named "Transient" (clipmarkers.py), so
Shift+Up / Shift+Down jump from one to the next and they move with the clip.

An onset is where the sound's short-term level (10 ms windows) rises at least RISE dB above the quietest level of the
50 ms before it and reaches FLOOR dBFS; two onsets are at least GAP seconds apart."""
from __future__ import annotations

import numpy as np

from . import clipmarkers, markers
from .project import EditError, Project

RATE = 48000
HOP = 480                         # 10 ms
LOOK = 5                          # windows looked back (50 ms)
RISE = 9.0                        # dB
FLOOR = -45.0                     # dBFS
GAP = 0.1                         # s
NAME = "Transient"
COLOR = "orange"


def onsets(x: np.ndarray, rate: int = RATE) -> list[int]:
    """Sample positions where sounds start in `x` ((samples,) or (samples, channels))."""
    x = np.asarray(x, np.float32)
    if x.ndim == 2:
        x = np.abs(x).max(axis=1)
    n = len(x) // HOP
    if n < 2:
        return []
    w = x[:n * HOP].reshape(n, HOP)
    db = 10 * np.log10(np.maximum((w.astype(np.float64) ** 2).mean(axis=1), 1e-12))
    out, last = [], -10 ** 9
    gap = int(GAP * rate / HOP)
    for k in range(1, n):
        before = db[max(0, k - LOOK):k].min()
        if db[k] >= FLOOR and db[k] - before >= RISE and k - last >= gap:
            # the onset's own sample: the first in the window above half its peak
            seg = np.abs(x[k * HOP - HOP:(k + 1) * HOP]) if k else np.abs(x[:HOP])
            top = seg.max()
            first = int(np.argmax(seg >= top / 2)) + (k * HOP - HOP)
            out.append(first)
            last = k
    return out


def frames(x: np.ndarray, fps: float, rate: int = RATE) -> list[int]:
    """Onsets as clip frames from the clip's first frame (each kept once)."""
    spf = rate / fps
    return sorted({int(s // spf) for s in onsets(x, rate)})


def mark(p: Project, clip_id: str, rel_frames) -> int:
    """Replace the clip's Transient markers by ones at `rel_frames` (from its first frame). Returns how many."""
    found = p.find(clip_id)
    if found is None:
        raise EditError("That clip is no longer on the timeline.")
    t, c = found
    p._writable(t)
    keep = [m for m in clipmarkers.of(c) if not (m["name"] == NAME and m["color"] == COLOR)]
    new = []
    for r in rel_frames:
        if 0 <= r < c.frames:
            m = markers.normal({"name": NAME, "color": COLOR})
            m["frame"] = c.src_in + int(r)
            if not any(k["frame"] == m["frame"] for k in keep):
                new.append(m)
    clipmarkers._store(c, keep + new)
    return len(new)


def clear(p: Project, clip_id: str) -> int:
    return mark(p, clip_id, [])
