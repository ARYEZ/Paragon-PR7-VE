"""Resolve's Magic Mask without its trained model (no Qt): a matte that follows one thing through a shot.
You put a point on the thing (Center X / Y, as Object Removal's box); PR7-VE takes the colour there and grows the
region of similar colour joined to it (Tolerance), so the matte is the connected patch of that colour, not every
pixel of it in the frame. With Track on, the point follows the thing from frame to frame with optflow.flow (the
motion measured between frames), so the matte moves with it. Softness feathers the edge. It finds a thing by its
colour, not by what it is: a person in a red coat against a grey wall works, a face against a wall of the same tone
doesn't. Frames are read small (LONG on the long side) and the mattes are cached per file, clip range and settings."""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np

LONG = 256                    # frames are analysed this many pixels on their long side
TOL_MAX = 0.6                 # Tolerance 100: colours this far apart (RGB distance, 0..1 units) still join
SOFT = 0.04                   # Softness 100: the edge is feathered over this share of the frame height
VERSION = 1


def size(width: int, height: int) -> tuple[int, int]:
    s = LONG / max(width, height)
    return max(8, round(width * s)), max(8, round(height * s))


def seed(e: dict, w: int, h: int) -> tuple[float, float]:
    """The point in pixels: Center X / Y in % of the half frame from the middle, Y up (Object Removal's units)."""
    return w / 2 + e["x"] / 100 * w / 2, h / 2 - e["y"] / 100 * h / 2


def grow(rgb: np.ndarray, at: tuple[float, float], tolerance: float) -> np.ndarray:
    """The region of colours within `tolerance` (0..1 RGB distance) of the colour round `at`, joined to `at` through
    4-neighbours: a bool (h, w) array. Empty when `at` is outside the picture."""
    h, w = rgb.shape[:2]
    x, y = int(round(at[0] - 0.5)), int(round(at[1] - 0.5))
    if not (0 <= x < w and 0 <= y < h):
        return np.zeros((h, w), bool)
    f = rgb.astype(np.float32) / 255 if rgb.dtype == np.uint8 else rgb.astype(np.float32)
    ref = f[max(0, y - 1):y + 2, max(0, x - 1):x + 2].reshape(-1, 3).mean(axis=0)
    similar = np.sqrt(((f - ref) ** 2).sum(axis=2)) <= tolerance
    region = np.zeros((h, w), bool)
    region[y, x] = True
    while True:
        grown = region.copy()
        grown[1:] |= region[:-1]
        grown[:-1] |= region[1:]
        grown[:, 1:] |= region[:, :-1]
        grown[:, :-1] |= region[:, 1:]
        grown &= similar
        grown[y, x] = True
        if np.array_equal(grown, region):
            return region
        region = grown


def feather(m: np.ndarray, radius: float) -> np.ndarray:
    """A 0..1 matte blurred by a box of about `radius` pixels each way (twice, close to a Gaussian)."""
    out = m.astype(np.float32)
    r = int(round(radius))
    if r < 1:
        return out
    for _ in range(2):
        for axis in (0, 1):
            pad = [(0, 0), (0, 0)]
            pad[axis] = (r + 1, r)
            c = np.cumsum(np.pad(out, pad, mode="edge"), axis=axis)
            hi = np.take(c, np.arange(2 * r + 1, c.shape[axis]), axis=axis)
            lo = np.take(c, np.arange(0, c.shape[axis] - 2 * r - 1), axis=axis)
            out = (hi - lo) / (2 * r + 1)
    return out


def matte(rgb: np.ndarray, at: tuple[float, float], e: dict) -> np.ndarray:
    """One frame's matte, 0..1 (Invert turns it over)."""
    h = rgb.shape[0]
    m = feather(grow(rgb, at, e["tolerance"] / 100 * TOL_MAX), e["softness"] / 100 * SOFT * h)
    return 1.0 - m if e.get("invert", 0) >= 0.5 else m


def grey(rgb: np.ndarray) -> np.ndarray:
    f = rgb.astype(np.float32)
    return 0.2126 * f[..., 0] + 0.7152 * f[..., 1] + 0.0722 * f[..., 2]


def follow(pictures: list[np.ndarray], start: tuple[float, float]) -> list[tuple[float, float]]:
    """The point on each picture: `start` on the first, then moved by the measured motion at the point."""
    from . import optflow
    out = [start]
    for a, b in zip(pictures, pictures[1:]):
        x, y = out[-1]
        h, w = a.shape[:2]
        d = optflow.flow(grey(a), grey(b))
        ix, iy = min(w - 1, max(0, int(round(x - 0.5)))), min(h - 1, max(0, int(round(y - 0.5))))
        dx, dy = d[max(0, iy - 1):iy + 2, max(0, ix - 1):ix + 2].reshape(-1, 2).mean(axis=0)
        out.append((min(w - 0.5, max(0.5, x + float(dx))), min(h - 0.5, max(0.5, y + float(dy)))))
    return out


def mattes(pictures: list[np.ndarray], e: dict) -> list[np.ndarray]:
    """A matte per picture: the point placed on the first, followed when Track is on."""
    if not pictures:
        return []
    h, w = pictures[0].shape[:2]
    first = seed(e, w, h)
    points = follow(pictures, first) if e.get("track", 1) >= 0.5 else [first] * len(pictures)
    return [matte(p, at, e) for p, at in zip(pictures, points)]


def key(path: str, sources: list[int], e: dict, w: int, h: int, stamp: str | None = None) -> str:
    """`stamp`: the file whose size and time count (an image sequence's resource isn't a file)."""
    st = os.stat(stamp or path)
    params = {k: e[k] for k in ("x", "y", "tolerance", "softness", "invert", "track")}
    text = json.dumps([VERSION, str(path), st.st_size, st.st_mtime_ns, sources, params, w, h], sort_keys=True)
    return hashlib.sha1(text.encode()).hexdigest()[:16]


def read(engine, path: str, sources: list[int], w: int, h: int) -> list[np.ndarray]:
    """The file's pictures at those frames, w x h."""
    src = engine.media(str(path))
    try:
        src["audio_index"] = -1
        out = []
        for n in sources:
            pic = src.picture(max(0, min(n, src.length - 1)), w, h)
            out.append(np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].copy())
        return out
    finally:
        src.close()


def maps(engine, path: str, sources: list[int], e: dict, head: int, tail: int, folder: str, write,
         stamp: str | None = None) -> str:
    """The clip's mattes as a numbered map sequence for MLT's `shape` (map i = wrapper frame i: the first matte held
    over `head` frames before the clip and the last over `tail` after), made once per content. `write(path, matte)`
    writes one map. Returns FFmpeg's pattern path."""
    w, h = size(engine.width, engine.height)
    out = os.path.join(folder, "magic-" + key(path, sources, e, w, h, stamp))
    done = os.path.join(out, "done")
    if not os.path.exists(done):
        os.makedirs(out, exist_ok=True)
        ms = mattes(read(engine, path, sources, w, h), e)
        frames = [ms[0]] * head + ms + [ms[-1]] * tail
        for i, m in enumerate(frames):
            write(os.path.join(out, f"m{i:05d}.pgm"), m)
        open(done, "w").close()
    return os.path.join(out, "m%05d.pgm")
