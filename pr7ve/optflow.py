"""Resolve's Optical Flow retime (Retime Process > Optical Flow), no Qt, no MLT.

Slow motion by Nearest repeats frames (a stutter) and Frame Blend dissolves them (a ghost). Optical Flow draws the
frame that would have been there: it measures how every part of the picture moved between two source frames and
moves the parts part of the way.

  flow     dense motion between two grey frames: Lucas-Kanade (each spot's movement from the brightness gradients
           in a window around it), coarse to fine over a pyramid, so big moves are found at a small size first and
           refined at each larger one. Measured at up to FLOW_WIDTH pixels wide (motion is smooth; it's quick).
  between  the frame at fraction t from a to b: a pulled forward along the motion and b pulled back, mixed by
           (1 - t, t); where the two disagree (something appeared or was uncovered) the nearer frame wins, so
           edges don't double.

FFmpeg's minterpolate does this as a whole-stream filter that can't seek, so it can't run in MLT's timeline; PR7-VE
renders the retimed clip once (`render`, a PNG sequence encoded by MLT) and the clip plays that render (`swap`;
`restore` goes back, as Render in Place's Decompose)."""
from __future__ import annotations

import copy
from pathlib import Path

import numpy as np

from .project import EditError
from . import speed

FLOW_WIDTH = 480        # motion is measured at most this wide
LEVELS = 4              # pyramid levels (each half the size)
ITERS = 3               # refinements per level
WINDOW = 7              # the Lucas-Kanade window (pixels at that level)
DISAGREE = 0.12         # a warped difference above this share of full scale counts as an occlusion


def grey(rgb: np.ndarray) -> np.ndarray:
    a = rgb[..., :3].astype(np.float32) / 255
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def _box(a: np.ndarray, r: int) -> np.ndarray:
    p = np.pad(a, ((r + 1, r), (r + 1, r)), mode="edge").cumsum(0).cumsum(1)
    n = 2 * r + 1
    h, w = a.shape
    return (p[n:n + h, n:n + w] - p[:h, n:n + w] - p[n:n + h, :w] + p[:h, :w]) / (n * n)


def _half(a: np.ndarray) -> np.ndarray:
    h, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
    a = a[:h, :w]
    return (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]) / 4


def sample(img: np.ndarray, fx: np.ndarray, fy: np.ndarray) -> np.ndarray:
    """img (h, w[, c]) read at x + fx, y + fy (bilinear, edges clamped)."""
    h, w = img.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    x = np.clip(xs + fx, 0, w - 1)
    y = np.clip(ys + fy, 0, h - 1)
    x0, y0 = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    ax, ay = x - x0, y - y0
    if img.ndim == 3:
        ax, ay = ax[..., None], ay[..., None]
    top = img[y0, x0] * (1 - ax) + img[y0, x1] * ax
    bot = img[y1, x0] * (1 - ax) + img[y1, x1] * ax
    return top * (1 - ay) + bot * ay


def _resize_flow(f: np.ndarray, h: int, w: int) -> np.ndarray:
    """A flow field (fh, fw, 2) to (h, w, 2), its vectors scaled with the size."""
    fh, fw = f.shape[:2]
    ys = (np.arange(h) + 0.5) * fh / h - 0.5
    xs = (np.arange(w) + 0.5) * fw / w - 0.5
    gy, gx = np.meshgrid(ys, xs, indexing="ij")
    out = np.empty((h, w, 2), np.float32)
    for c in (0, 1):
        out[..., c] = _bilinear(f[..., c], gx, gy)
    out[..., 0] *= w / fw
    out[..., 1] *= h / fh
    return out


def _bilinear(a: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    h, w = a.shape
    x = np.clip(x, 0, w - 1)
    y = np.clip(y, 0, h - 1)
    x0, y0 = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    ax, ay = x - x0, y - y0
    return (a[y0, x0] * (1 - ax) + a[y0, x1] * ax) * (1 - ay) + (a[y1, x0] * (1 - ax) + a[y1, x1] * ax) * ay


def flow(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The motion from grey frame a to grey frame b: (h, w, 2) pixels (dx, dy) so a(x) ~ b(x + d)."""
    h, w = a.shape
    scale = min(1.0, FLOW_WIDTH / w)
    if scale < 1:
        sh, sw = max(8, int(h * scale)), max(8, int(w * scale))
        ys, xs = np.meshgrid((np.arange(sh) + 0.5) / scale - 0.5, (np.arange(sw) + 0.5) / scale - 0.5, indexing="ij")
        a_s, b_s = _bilinear(a, xs, ys), _bilinear(b, xs, ys)
    else:
        a_s, b_s = a, b
    pa, pb = [a_s.astype(np.float32)], [b_s.astype(np.float32)]
    for _ in range(LEVELS - 1):
        if min(pa[-1].shape) < 16:
            break
        pa.append(_half(pa[-1]))
        pb.append(_half(pb[-1]))
    f = np.zeros(pa[-1].shape + (2,), np.float32)
    for lvl in range(len(pa) - 1, -1, -1):
        A, B = pa[lvl], pb[lvl]
        if f.shape[:2] != A.shape:
            f = _resize_flow(f, *A.shape)
        gy, gx = np.gradient(A)
        r = WINDOW // 2
        ixx, iyy, ixy = _box(gx * gx, r), _box(gy * gy, r), _box(gx * gy, r)
        det = ixx * iyy - ixy * ixy
        ok = det > 1e-7
        for _ in range(ITERS):
            Bw = sample(B, f[..., 0], f[..., 1])
            it = Bw - A
            bx, by = _box(gx * it, r), _box(gy * it, r)
            safe = np.where(ok, det, 1.0)
            dx = np.where(ok, -(iyy * bx - ixy * by) / safe, 0.0)
            dy = np.where(ok, -(ixx * by - ixy * bx) / safe, 0.0)
            f[..., 0] += np.clip(dx, -2, 2)
            f[..., 1] += np.clip(dy, -2, 2)
            f[..., 0] = _box(f[..., 0], 1)               # a little smoothing: one wrong spot doesn't tear
            f[..., 1] = _box(f[..., 1], 1)
    return _resize_flow(f, h, w) if f.shape[:2] != (h, w) else f


def between(a: np.ndarray, b: np.ndarray, t: float, f_ab: np.ndarray, f_ba: np.ndarray) -> np.ndarray:
    """The RGB(A) frame at fraction t (0..1) from a to b, given the flows both ways; uint8 like a and b."""
    if t <= 1e-4:
        return a.copy()
    if t >= 1 - 1e-4:
        return b.copy()
    af, bf = a.astype(np.float32), b.astype(np.float32)
    from_a = sample(af, -t * f_ab[..., 0], -t * f_ab[..., 1])
    from_b = sample(bf, -(1 - t) * f_ba[..., 0], -(1 - t) * f_ba[..., 1])
    wa = np.full(a.shape[:2], 1 - t, np.float32)
    differ = np.abs(from_a[..., :3] - from_b[..., :3]).mean(-1) / 255 > DISAGREE
    wa = np.where(differ, 1.0 if t < 0.5 else 0.0, wa)[..., None]
    return np.clip(from_a * wa + from_b * (1 - wa), 0, 255).astype(np.uint8)


HANDLE = 12             # extra retimed frames rendered each side (room for trims and transitions)
CRF = 12                # the render's quality (H.264): close to the source


def check(p, clip_id: str):
    """(track, clip, media) of a retimed video clip of a file that Optical Flow can render; EditError otherwise."""
    try:
        t, c = p.find(clip_id)
    except KeyError:
        raise EditError("That clip isn't on the timeline.") from None
    m = p.media.get(c.media)
    if t.kind != "video" or m is None or m.kind != "file" or m.still or not m.video:
        raise EditError("Optical Flow works on video clips of video files.")
    if not speed.retimed(c):
        raise EditError("Change the clip's speed first: Optical Flow draws the in-between frames of a retimed clip.")
    if t.locked:
        raise EditError("The clip's track is locked.")
    return t, c, m


def plan(p, clip_id: str) -> tuple[int, int, list[float]]:
    """(first, last, source frame per retimed frame first..last): the clip plus up to HANDLE frames each side,
    clamped to what the retime can show."""
    t, c, m = check(p, clip_id)
    total = speed.total(c, m.frames)
    first = max(0, c.src_in - HANDLE)
    last = min(total - 1, c.src_out + HANDLE)
    top = m.frames - 1
    return first, last, [min(top, max(0.0, speed.source_at(c, w))) for w in range(first, last + 1)]


def out_path(folder, name: str) -> Path:
    """`<name> Optical Flow.mp4` in `folder`, numbered when taken."""
    folder = Path(folder)
    stem = f"{Path(name).stem} Optical Flow"
    out, n = folder / (stem + ".mp4"), 2
    while out.exists():
        out, n = folder / f"{stem} {n}.mp4", n + 1
    return out


def render(read, sources: list[float], write, progress=None, stop=None) -> bool:
    """Every frame of `sources` (fractional source frames) drawn from the two source frames around it:
    `read(i)` -> RGBA uint8 (h, w, 4), `write(n, frame)`. Flows are measured once per source pair. False = stopped."""
    cache: dict[int, np.ndarray] = {}
    flows: dict[int, tuple] = {}

    def frame(i):
        if i not in cache:
            if len(cache) > 6:
                cache.pop(min(cache))
            cache[i] = read(i)
        return cache[i]

    top = int(max(sources)) if sources else 0
    for n, s in enumerate(sources):
        if stop is not None and stop.is_set():
            return False
        i = int(np.floor(s))
        f = s - i
        if f < 1e-4 or i + 1 > top:
            out = frame(min(i, top))
        elif f > 1 - 1e-4:
            out = frame(i + 1)
        else:
            a, b = frame(i), frame(i + 1)
            if i not in flows:
                if len(flows) > 2:
                    flows.pop(min(flows))
                ga, gb = grey(a), grey(b)
                flows[i] = (flow(ga, gb), flow(gb, ga))
            out = between(a, b, f, *flows[i])
        write(n, out)
        if progress:
            progress(n + 1, len(sources))
    return True


def swap(p, clip_id: str, media_id: str, first: int):
    """The clip plays the render (its retimed frame first = the render's frame 0); what it was goes in
    props["flow_from"]. The retime and its process go: the picture is already retimed."""
    t, c = p.find(clip_id)
    p._writable(t)
    m = p.media[media_id]
    if c.src_out - first >= m.frames:
        raise EditError("The render is shorter than the clip: it wasn't swapped in.")
    c.props["flow_from"] = {"media": c.media, "src_in": c.src_in, "src_out": c.src_out,
                            "retime": copy.deepcopy(c.props.get("retime")),
                            "retime_process": c.props.get("retime_process", ""), "first": first}
    c.props.pop("retime", None)
    c.props.pop("retime_process", None)
    c.media, c.src_in, c.src_out = media_id, c.src_in - first, c.src_out - first


def restore(p, clip_id: str):
    """The clip back on its retimed original, keeping trims made since (frame for frame)."""
    t, c = p.find(clip_id)
    p._writable(t)
    was = c.props.get("flow_from")
    if not was:
        raise EditError("That clip wasn't rendered with Optical Flow.")
    if was["media"] not in p.media:
        raise EditError("The original media isn't in the project any more.")
    frames = c.frames
    c.media = was["media"]
    c.src_in = was["first"] + c.src_in                       # the render's frame 0 was retimed frame `first`
    c.src_out = c.src_in + frames - 1
    if was.get("retime") is not None:
        c.props["retime"] = copy.deepcopy(was["retime"])
    if was.get("retime_process"):
        c.props["retime_process"] = was["retime_process"]
    c.props.pop("flow_from", None)
