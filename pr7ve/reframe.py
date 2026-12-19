"""Resolve's Smart Reframe (Inspector > Smart Reframe), without a trained model (no Qt, no MLT).

When a clip's picture is bigger than the frame (Scaling set to Fill or Crop, or zoomed in: a widescreen clip in a
vertical timeline), only part of it shows, and Smart Reframe pans that part to follow what matters. Resolve uses its
Neural Engine to find the object of interest; here each frame's interest is measured from the picture itself:

  motion   how much each spot changed since the frame before (what moves is usually the subject)
  detail   edges and texture (a face, text, a product) against flat background
  centre   a gentle pull to the middle, so an empty frame stays put

The centre of that map, frame by frame, is smoothed with a centred Gaussian (a camera operator's pan: no jitter, no
lag), held still when it hardly moves at all, turned into Position X / Y keys that never show the picture's edge, and
thinned to a key every KEY_STEP frames. `analyse` reads frames through `read(frame) -> grey array` (the clip's whole
source picture), so the window and the tests decide where frames come from."""
from __future__ import annotations

import numpy as np

STEP = 2              # every second frame is read (the path is smooth anyway; halves the work)
KEY_STEP = 6          # a Position key every this many frames
SMOOTH_S = 0.5        # the pan's time constant (seconds), as a calm operator
HOLD = 0.03           # an axis that moves less than this share of the picture over the clip stays still
MOTION, DETAIL = 3.0, 1.0
CENTRE_PULL = 0.15    # the centre's share of the interest when a frame has little of its own


def _blur(a: np.ndarray, r: int) -> np.ndarray:
    """A box blur of radius r (summed-area table; edges clamped)."""
    if r < 1:
        return a
    p = np.pad(a, r + 1, mode="edge").cumsum(0).cumsum(1)
    n = 2 * r + 1
    h, w = a.shape
    s = p[n:n + h, n:n + w] - p[:h, n:n + w] - p[n:n + h, :w] + p[:h, :w]
    return s / (n * n)


def interest(g: np.ndarray, prev: np.ndarray | None) -> tuple[float, float]:
    """The centre of one frame's interest as fractions of its width and height (0..1, from the top left)."""
    h, w = g.shape
    gx = np.abs(np.diff(g, axis=1, append=g[:, -1:]))
    gy = np.abs(np.diff(g, axis=0, append=g[-1:, :]))
    m = DETAIL * (gx + gy)
    if prev is not None and prev.shape == g.shape:
        m = m + MOTION * np.abs(g - prev)
    m = _blur(m, max(1, w // 40))
    m = np.maximum(m - np.percentile(m, 75), 0) ** 2     # only the strongest quarter counts, the best most
    total = float(m.sum())
    ys, xs = (np.arange(h) + 0.5) / h, (np.arange(w) + 0.5) / w
    if total <= 1e-9:
        return 0.5, 0.5
    cx = float((m.sum(0) * xs).sum() / total)
    cy = float((m.sum(1) * ys).sum() / total)
    strength = min(1.0, total / (m.size * 1e-2 + 1e-9))   # a frame with little going on leans to the middle
    pull = CENTRE_PULL * (1 - strength)
    return cx * (1 - pull) + 0.5 * pull, cy * (1 - pull) + 0.5 * pull


def smooth(path: list[tuple[float, float]], fps: float, step: int = STEP) -> list[tuple[float, float]]:
    """A Gaussian of SMOOTH_S seconds over the path, centred (no lag). The ends are extended along the path's own
    slope (odd reflection), so a steady pan keeps its speed right to the first and last frame instead of easing in.
    An axis that moves less than HOLD all through stays still at its average (no drift on a still subject)."""
    if len(path) < 2:
        return list(path)
    a = np.asarray(path, np.float64)
    sigma = max(0.5, SMOOTH_S * fps / step)
    r = int(np.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    out = np.empty_like(a)
    n = len(a)
    for c in (0, 1):
        v = a[:, c]
        idx = np.arange(1, r + 1)
        head = 2 * v[0] - v[np.minimum(idx, n - 1)][::-1]
        tail = 2 * v[-1] - v[np.maximum(n - 1 - idx, 0)]
        out[:, c] = np.convolve(np.concatenate([head, v, tail]), k, mode="valid")
        if out[:, c].max() - out[:, c].min() < HOLD:
            out[:, c] = out[:, c].mean()
    return [(float(x), float(y)) for x, y in out]


def analyse(read, frames: int, fps: float, stop=None, progress=None) -> dict[int, tuple[float, float]]:
    """{clip frame: (cx, cy)} for every STEP-th frame and the last, smoothed. `read(f)` gives frame f of the clip's
    source as a grey array; None from it ends the reading there."""
    at = list(range(0, max(1, frames), STEP))
    if frames > 1 and at[-1] != frames - 1:
        at.append(frames - 1)
    raw, prev, got = [], None, []
    for n, f in enumerate(at):
        if stop is not None and stop.is_set():
            return {}
        g = read(f)
        if g is None:
            break
        raw.append(interest(g, prev))
        got.append(f)
        prev = g
        if progress:
            progress(n + 1, len(at))
    return dict(zip(got, smooth(raw, fps)))


def overflow(box_w: float, box_h: float, frame_w: float, frame_h: float) -> tuple[float, float]:
    """How far (project pixels) the picture may move each way before an edge shows."""
    return max(0.0, (box_w - frame_w) / 2), max(0.0, (box_h - frame_h) / 2)


def position(cx: float, cy: float, box_w: float, box_h: float, frame_w: float, frame_h: float) -> tuple[float, float]:
    """Position X / Y (project pixels, Y up) that bring the source point (cx, cy) to the frame's middle, as far as
    the picture's edges allow."""
    ox, oy = overflow(box_w, box_h, frame_w, frame_h)
    x = min(ox, max(-ox, (0.5 - cx) * box_w))
    y = min(oy, max(-oy, (cy - 0.5) * box_h))
    return round(x, 2), round(y, 2)


def keys_from(centres: dict, box_w: float, box_h: float, frame_w: float, frame_h: float,
              key_step: int = KEY_STEP) -> dict[str, tuple]:
    """{"x": keys, "y": keys} (clip frames, linear) every key_step frames and the last; an axis with no room to
    move gets no keys."""
    if not centres:
        return {}
    fs = sorted(centres)
    picked = [f for f in fs if f % key_step == 0 or f == fs[-1]] or fs
    ox, oy = overflow(box_w, box_h, frame_w, frame_h)
    out = {}
    for param, axis, room in (("x", 0, ox), ("y", 1, oy)):
        if room <= 0:
            continue
        ks = [(f, position(*centres[f], box_w, box_h, frame_w, frame_h)[axis], "linear") for f in picked]
        if len({v for _f, v, _e in ks}) == 1:                 # it never moves: one key
            ks = ks[:1]
        out[param] = tuple(ks)
    return out


def picture_box(p, clip) -> tuple[float, float] | None:
    """The clip's picture size in project pixels as it shows (Scaling and Zoom applied), or None when it isn't a
    video file's picture. Zoom must not be animated (it's read at the clip's first frame)."""
    from . import clipattrs, keys, scaling
    m = p.media.get(clip.media)
    if m is None or m.kind not in ("file", "subclip") or not m.video or not m.width or not m.height:
        return None
    W, H = p.width, p.height
    mw, mh = clipattrs.oriented(m)
    sc = scaling.active(clip, m, p) or "fit"
    _l, _t, bw, bh = scaling.box(sc, mw, mh, W, H, W, H)
    zx, zy = keys.zoom_xy(clip, 0)
    return bw * zx, bh * zy


def check(p, clip) -> str | None:
    """Why Smart Reframe can't act on this clip, or None."""
    from . import keys
    box = picture_box(p, clip)
    if box is None:
        return "Smart Reframe works on a clip of a video file."
    if keys.animated(clip, "zoom") or keys.animated(clip, "zoom_y"):
        return "Smart Reframe needs a steady Zoom: remove the clip's Zoom keyframes first."
    if overflow(*box, p.width, p.height) == (0.0, 0.0):
        return ("The whole picture already shows, so there's nothing to pan: set the clip's Scaling to Fill (or "
                "zoom in) first, as for a widescreen clip in a vertical timeline.")
    return None
