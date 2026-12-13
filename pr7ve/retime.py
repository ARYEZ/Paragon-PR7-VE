"""Retime Process (Resolve's Inspector > Retime And Scaling, no Qt, no MLT): how a retimed clip's picture makes the
frames between source frames. "" = Nearest (each retimed frame shows the source frame it lands in, what MLT's
timewarp does); "blend" = Frame Blend (it lands between source frames i and i + 1 at a fraction a: the two are mixed,
i at 1 - a and i + 1 at a, so slow motion dissolves instead of stuttering). Resolve's third choice, Optical Flow,
needs motion estimation FFmpeg only offers as a whole-stream filter (minterpolate), which can't seek: not offered.

build.py plays Frame Blend as two lanes of single source frames (`lanes`) with the upper one's opacity keyed per frame
(`alpha_keys`), composited by MLT's affine transition."""

from __future__ import annotations

import math

from . import speed

PROCESSES = {"": "Nearest", "blend": "Frame Blend"}
EPS = 1e-6


def of(clip) -> str:
    """The clip's process ("" or "blend")."""
    v = str(clip.get("retime_process") or "")
    return v if v in PROCESSES else ""


def blends(clip, kind: str, still: bool = False) -> bool:
    """Whether this clip's picture is frame-blended: a video clip, retimed, set to Frame Blend."""
    return kind == "video" and not still and of(clip) == "blend" and speed.retimed(clip)


def plan(clip, first: int, last: int, last_src: int) -> list[tuple[int, int, float]]:
    """(i, j, a) for retimed frames first..last: the source frames below / above where it lands and j's share."""
    out = []
    for w in range(first, last + 1):
        s = max(0.0, min(float(last_src), speed.source_at(clip, w)))
        i = min(last_src, int(math.floor(s + EPS)))
        a = s - i
        if a < EPS or i >= last_src:
            a = 0.0
        out.append((i, min(last_src, i + 1), round(a, 4)))
    return out


def runs(frames: list[int]) -> list[tuple[int, int]]:
    """Source frames as playlist cuts (first, last): one cut while the frames run on by one."""
    out: list[list[int]] = []
    for f in frames:
        if out and f == out[-1][1] + 1:
            out[-1][1] = f
        else:
            out.append([f, f])
    return [(a, b) for a, b in out]


def lanes(clip, first: int, last: int, last_src: int):
    """(lower cuts, upper cuts, upper weights per frame) for build.py."""
    p = plan(clip, first, last, last_src)
    return runs([i for i, _j, _a in p]), runs([j for _i, j, _a in p]), [a for _i, _j, a in p]


def alpha_keys(weights: list[float]) -> str:
    """MLT keyframes for brightness's alpha: a key where a frame's weight isn't the straight line between its
    neighbours (MLT draws straight lines between keys), so a steady slow motion keeps few keys."""
    n = len(weights)
    keys = []
    for k, a in enumerate(weights):
        if 0 < k < n - 1 and abs((weights[k - 1] + weights[k + 1]) / 2 - a) < 1e-4:
            continue
        keys.append(f"{k}={a:g}")
    return ";".join(keys)
