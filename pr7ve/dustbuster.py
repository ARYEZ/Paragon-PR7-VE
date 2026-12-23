"""Resolve's Dust Buster (no Qt, no MLT): a speck on one frame of a file is covered with the same patch of the frame
before or after it, whichever matches the frame round the patch better (Resolve's automatic choice), or the one the
user asks for.

A repair lives on the media (`Media.dust` = [{frame, box, from, file}]: the speck is on the file's frame, whichever
clip shows it) as a PNG the size of the picture, see-through except the patch (`patch`). build.py lays each one over
the file's own producer for that one frame (MLT's watermark with in = out = the frame: its picture is read as frame
0 there, so one picture is enough). Undo keeps the list; the PNGs stay in the cache folder, named by content."""
from __future__ import annotations

import hashlib
import os

import numpy as np

from . import overlays
from .project import EditError

RING = 0.5            # the ring compared round the box, as a share of the box's smaller side (at least RING_MIN px)
RING_MIN = 3
FEATHER = 2           # px of soft edge inside the patch
MIN_BOX = 0.005       # the smallest box side, as a share of the frame


def box_px(box, w: int, h: int) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) pixels of a box in frame shares, inside the frame, at least one pixel."""
    x, y, bw, bh = (float(v) for v in box)
    x0, y0 = int(round(max(0.0, min(1.0, x)) * w)), int(round(max(0.0, min(1.0, y)) * h))
    x1, y1 = int(round(max(0.0, min(1.0, x + bw)) * w)), int(round(max(0.0, min(1.0, y + bh)) * h))
    return x0, y0, max(x0 + 1, min(w, x1)), max(y0 + 1, min(h, y1))


def _ring(a: np.ndarray, box, w: int, h: int) -> np.ndarray:
    x0, y0, x1, y1 = box_px(box, w, h)
    r = max(RING_MIN, int(min(x1 - x0, y1 - y0) * RING))
    outer = a[max(0, y0 - r):min(h, y1 + r), max(0, x0 - r):min(w, x1 + r), :3].astype(np.float32)
    keep = np.ones(outer.shape[:2], bool)
    keep[y0 - max(0, y0 - r):y1 - max(0, y0 - r), x0 - max(0, x0 - r):x1 - max(0, x0 - r)] = False
    return outer[keep]


def best_source(prev: np.ndarray | None, cur: np.ndarray, nxt: np.ndarray | None, box) -> int:
    """-1 (the frame before) or 1 (after): the one whose ring round the box is closer to this frame's ring."""
    h, w = cur.shape[:2]
    here = _ring(cur, box, w, h)
    scores = {}
    for way, other in ((-1, prev), (1, nxt)):
        if other is not None and other.shape == cur.shape:
            scores[way] = float(np.mean(np.abs(_ring(other, box, w, h) - here)))
    if not scores:
        raise EditError("Dust Buster needs a frame before or after this one.")
    return min(scores, key=lambda k: (scores[k], k))


def patch(other: np.ndarray, box) -> np.ndarray:
    """The picture's size, see-through except the box, which holds `other`'s pixels (edges feathered)."""
    h, w = other.shape[:2]
    x0, y0, x1, y1 = box_px(box, w, h)
    out = np.zeros((h, w, 4), np.uint8)
    out[y0:y1, x0:x1, :3] = other[y0:y1, x0:x1, :3]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    edge = np.minimum.reduce([xx - x0, x1 - 1 - xx, yy - y0, y1 - 1 - yy]).astype(np.float32)
    out[y0:y1, x0:x1, 3] = (np.clip((edge + 1) / (FEATHER + 1), 0, 1) * 255).astype(np.uint8)
    return out


def write(rgba: np.ndarray) -> str:
    """The patch as a PNG in the cache folder (overlays'), named by its content."""
    name = "dust-" + hashlib.sha1(rgba.tobytes() + repr(rgba.shape).encode()).hexdigest()[:16] + ".png"
    path = os.path.join(overlays._folder(), name)
    if not os.path.exists(path):
        overlays.write_png(path, rgba)
    return path


def check(p, media_id: str):
    m = p.media.get(media_id)
    if m is None or m.kind != "file" or not m.video or m.still or m.seq:
        raise EditError("Dust Buster works on video files.")
    from . import clipattrs
    if clipattrs.of(m)["rotate"]:
        raise EditError("Dust Buster can't repair a turned clip (Clip Attributes > Rotation).")
    return m


def entries(m) -> list[dict]:
    return [d for d in (getattr(m, "dust", None) or []) if isinstance(d, dict) and d.get("file")]


def at(m, frame: int) -> list[dict]:
    return [d for d in entries(m) if int(d.get("frame", -1)) == int(frame)]


def add(p, media_id: str, frame: int, box, way: int, file: str):
    m = check(p, media_id)
    if not 0 <= frame < m.frames:
        raise EditError("That frame isn't in the file.")
    if min(float(box[2]), float(box[3])) < MIN_BOX:
        raise EditError("Draw a bigger box round the speck.")
    m.dust = entries(m) + [{"frame": int(frame), "box": [round(float(v), 6) for v in box], "from": int(way),
                            "file": str(file)}]


def clear(p, media_id: str, frame: int | None = None) -> int:
    """Removes the repairs on a frame (None: every frame); returns how many went."""
    m = p.media.get(media_id)
    if m is None:
        return 0
    keep = [d for d in entries(m) if frame is not None and int(d["frame"]) != int(frame)]
    gone = len(entries(m)) - len(keep)
    m.dust = keep
    return gone


def key(m) -> tuple:
    """Part of the source producer's cache key."""
    return tuple((int(d["frame"]), d["file"]) for d in entries(m))
