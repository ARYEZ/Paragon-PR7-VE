"""Resolve's Automatic Dirt Removal (Resolve FX Revival), no Qt, no MLT.

Dust and specks on scanned film (or a dead spot on a sensor that comes and goes) last one frame; the picture under
them is there in the frames either side. Each frame is compared with its neighbours moved onto it along the measured
motion (optflow.py), so things that move don't count as dirt: where the frame differs from both neighbours by more
than STRENGTH's threshold and the two neighbours agree with each other, the pixel is replaced by their mean. Everything
else is left exactly as it was.

Like Optical Flow, it can't run inside MLT's timeline (it needs the frames either side), so the clip's footage is
rendered once (`render`, a PNG sequence encoded by MLT, HANDLE frames each side for trims and transitions) and the clip
plays that (`swap`; `restore` goes back, keeping trims)."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import optflow, speed
from .project import EditError

HANDLE = 12             # extra source frames rendered each side
CRF = 12
AGREE = 0.06            # the neighbours (moved onto the frame) agree within this share of full scale
GROW = 1                # a found speck grows by this many pixels (its soft edge goes too)


def threshold(strength: float) -> float:
    """How different (share of full scale) a pixel must be from both neighbours to count as dirt: Strength 0..100
    -> 0.40 .. 0.08."""
    s = max(0.0, min(100.0, strength)) / 100
    return 0.40 - 0.32 * s


def _grow(mask: np.ndarray, r: int) -> np.ndarray:
    out = mask.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out |= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out


def clean(prev: np.ndarray, cur: np.ndarray, nxt: np.ndarray, strength: float = 50.0) -> tuple[np.ndarray, int]:
    """(cur with its one-frame specks replaced, how many pixels were replaced); RGBA uint8 frames of one size."""
    g = optflow.grey(cur)
    moved = []
    for other in (prev, nxt):
        f = optflow.flow(g, optflow.grey(other))           # cur(x) ~ other(x + f)
        moved.append(optflow.sample(other.astype(np.float32), f[..., 0], f[..., 1]))
    a, b = moved
    c = cur.astype(np.float32)
    t = threshold(strength) * 255
    da = np.abs(c[..., :3] - a[..., :3]).max(-1)
    db = np.abs(c[..., :3] - b[..., :3]).max(-1)
    agree = np.abs(a[..., :3] - b[..., :3]).max(-1) <= AGREE * 255
    dirt = (da > t) & (db > t) & agree
    if not dirt.any():
        return cur.copy(), 0
    dirt = _grow(dirt, GROW) & agree
    out = c.copy()
    out[dirt, :3] = (a[dirt, :3] + b[dirt, :3]) / 2
    return np.clip(out + 0.5, 0, 255).astype(np.uint8), int(dirt.sum())


def check(p, clip_id: str):
    """(track, clip, media) of a video clip of a video file Dirt Removal can render; EditError otherwise."""
    try:
        t, c = p.find(clip_id)
    except KeyError:
        raise EditError("That clip isn't on the timeline.") from None
    m = p.media.get(c.media)
    if t.kind != "video" or m is None or m.kind != "file" or m.still or not m.video:
        raise EditError("Dirt Removal works on video clips of video files.")
    if speed.retimed(c):
        raise EditError("Dirt Removal works on clips at their own speed: render it before changing the speed.")
    if t.locked:
        raise EditError("The clip's track is locked.")
    if m.frames < 3:
        raise EditError("Dirt Removal needs at least three frames.")
    return t, c, m


def plan(p, clip_id: str) -> tuple[int, int]:
    """(first, last) source frames to render: the clip plus up to HANDLE frames each side."""
    _t, c, m = check(p, clip_id)
    return max(0, c.src_in - HANDLE), min(m.frames - 1, c.src_out + HANDLE)


def out_path(folder, name: str) -> Path:
    folder = Path(folder)
    stem = f"{Path(name).stem} Dirt Removed"
    out, n = folder / (stem + ".mp4"), 2
    while out.exists():
        out, n = folder / f"{stem} {n}.mp4", n + 1
    return out


def render(read, first: int, last: int, top: int, write, strength: float = 50.0, progress=None, stop=None):
    """Frames first..last cleaned (`read(i)` -> RGBA uint8 for 0..top, the file's last frame; `write(n, frame)` with
    n from 0; the file's own first and last frames are left as they are). Returns the pixels replaced, or None when
    stopped."""
    cache: dict[int, np.ndarray] = {}

    def frame(i):
        if i not in cache:
            for k in [k for k in cache if k < i - 1]:
                cache.pop(k)
            cache[i] = read(i)
        return cache[i]

    total = 0
    for n, i in enumerate(range(first, last + 1)):
        if stop is not None and stop.is_set():
            return None
        cur = frame(i)
        if i == 0 or i == top:                           # the file's ends: nothing to compare one side with
            out, k = cur, 0
        else:
            out, k = clean(frame(i - 1), cur, frame(i + 1), strength)
        total += k
        write(n, out)
        if progress:
            progress(n + 1, last - first + 1)
    return total


def swap(p, clip_id: str, media_id: str, first: int):
    """The clip plays the render (source frame `first` = its frame 0); what it was goes in props["dirt_from"]."""
    t, c = p.find(clip_id)
    p._writable(t)
    m = p.media[media_id]
    if c.src_out - first >= m.frames:
        raise EditError("The render is shorter than the clip: it wasn't swapped in.")
    c.props["dirt_from"] = {"media": c.media, "first": first}
    c.media, c.src_in, c.src_out = media_id, c.src_in - first, c.src_out - first


def restore(p, clip_id: str):
    """The clip back on its original footage, keeping trims made since."""
    t, c = p.find(clip_id)
    p._writable(t)
    was = c.props.get("dirt_from")
    if not was:
        raise EditError("That clip wasn't rendered with Dirt Removal.")
    if was["media"] not in p.media:
        raise EditError("The original media isn't in the project any more.")
    frames = c.frames
    c.media = was["media"]
    c.src_in = was["first"] + c.src_in
    c.src_out = c.src_in + frames - 1
    c.props.pop("dirt_from", None)
