"""Resolve's Timeline > Detect Scene Cuts: find where a clip's picture changes shot and blade it there (no Qt).

Each frame is read small (SIZE) and compared with the one before: half the change of its colour histogram (a new shot
has new colours), half the mean pixel change (the same colours rearranged). A shot starts where that score passes the
threshold and is the highest within MIN_SHOT frames either way, so a fast pan or a flash makes one cut, not several."""
from __future__ import annotations

import numpy as np

from .project import EditError, Project

SIZE = (64, 36)              # frames are compared this small: enough to see a cut, fast on long clips
BINS = 16                    # histogram bins per channel
THRESHOLD = 0.3              # Resolve's default sensitivity, as a 0..1 score
MIN_SHOT = 4                 # frames: two cuts closer than this are one


def score(a: np.ndarray, b: np.ndarray) -> float:
    """How different two frames (H x W x 3 uint8) are, 0 (the same) .. 1 (nothing in common)."""
    a = np.asarray(a, dtype=np.uint8)[..., :3]
    b = np.asarray(b, dtype=np.uint8)[..., :3]
    hist = 0.0
    for ch in range(3):        # bins as int: 8-bit values times BINS overflow
        ha = np.bincount(a[..., ch].ravel().astype(np.int32) * BINS // 256, minlength=BINS) / a[..., ch].size
        hb = np.bincount(b[..., ch].ravel().astype(np.int32) * BINS // 256, minlength=BINS) / b[..., ch].size
        hist += np.abs(ha - hb).sum() / 2
    pixels = np.abs(a.astype(np.int16) - b.astype(np.int16)).mean() / 255
    return float(0.5 * hist / 3 + 0.5 * pixels)


def scores(frames) -> list[float]:
    """Score of each frame against the one before it (the first frame scores 0)."""
    out, prev = [], None
    for f in frames:
        out.append(0.0 if prev is None else score(prev, f))
        prev = f
    return out


def find(values, threshold: float = THRESHOLD, min_shot: int = MIN_SHOT) -> list[int]:
    """Indexes where a new shot starts: above `threshold` and the highest within `min_shot` either way."""
    v = np.asarray(values, dtype=float)
    cuts = []
    for i in range(1, len(v)):
        if v[i] < threshold:
            continue
        lo, hi = max(1, i - min_shot), min(len(v), i + min_shot + 1)
        if v[i] < v[lo:hi].max() or (v[lo:i] == v[i]).any():
            continue                     # a higher score nearby (or an equal one earlier) is the cut
        cuts.append(i)
    return cuts


def read(engine, path: str, first: int, last: int, progress=None, stop=None):
    """The file's frames first..last (inclusive), small, as arrays; None when stopped."""
    src = engine.media(path)
    try:
        src["audio_index"] = -1
        out = []
        for n in range(first, last + 1):
            if stop is not None and stop.is_set():
                return None
            pic = src.picture(n, *SIZE)
            out.append(np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3])
            if progress is not None:
                progress(n - first + 1, last - first + 1)
        return out
    finally:
        src.close()


def detect(engine, path: str, first: int, last: int, threshold: float = THRESHOLD, progress=None, stop=None):
    """Source frames (first < f <= last) where a new shot starts in the file; None when stopped."""
    frames = read(engine, path, first, last, progress, stop)
    if frames is None:
        return None
    return [first + i for i in find(scores(frames), threshold)]


def check(p: Project, clip_id: str) -> None:
    """Refusals, said before any reading starts."""
    t, c = p.find(clip_id)
    m = p.media.get(c.media)
    if t.kind != "video" or m is None or m.kind != "file" or m.still or not m.video:
        raise EditError("scene cuts are found in video clips from files")
    if c.props.get("retime"):
        raise EditError(f"{m.name} has a speed change: detect its scene cuts first")
    if t.locked:
        raise EditError(f"track {t.name} is locked")


def blade_at(p: Project, clip_id: str, source_frames) -> int:
    """Blade the clip (and what's linked to it) where each source frame starts; returns the cuts made."""
    check(p, clip_id)
    t, c = p.find(clip_id)
    tracks = {p.find(i)[0].id for i in p.linked([clip_id])}
    start, src_in, src_out = c.start, c.src_in, c.src_out
    made = 0
    for f in sorted(set(source_frames)):
        if src_in < f <= src_out:
            p.blade(start + f - src_in, tracks)
            made += 1
    return made
