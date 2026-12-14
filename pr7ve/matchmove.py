"""Match move (Fusion's Tracker applied to a clip's position, the Fusion-lite tracker), no Qt, no MLT.

A "follower" (a title, a picture, any video clip) is placed over something in the picture below it. Match Move
follows that spot through the footage with tracker.py (the window tracker's pan search, run from the playhead to both
ends of where the two clips overlap) and writes the follower's Position X / Y keys, one per frame tracked, so it stays
stuck to the spot. The track is read from the timeline with the follower switched off (else the tracker would see the
follower itself, which doesn't move). Keys outside the tracked frames are kept.
"""
from __future__ import annotations

from .project import EditError

PATCH = 0.08          # the patch followed: this share of the frame's height either way of the spot


def spot(clip, frame: int, width: int, height: int) -> tuple[float, float]:
    """Where the follower's middle is on the screen at its own frame, in frame fractions (x right, y down)."""
    from . import keys
    x = keys.value_at(clip, "x", frame)
    y = keys.value_at(clip, "y", frame)
    return 0.5 + x / float(width or 1), 0.5 - y / float(height or 1)


def window(x: float, y: float) -> dict:
    """A tracker window round the spot (tracker.track reads its centre and size)."""
    return {"shape": "rectangle", "x": x, "y": y, "w": 2 * PATCH, "h": 2 * PATCH, "points": ()}


def overlap(p, follower, tracked) -> tuple[int, int]:
    """The timeline frames both clips cover, first and last (EditError when they don't meet)."""
    a = max(follower.start, tracked.start)
    b = min(follower.start + follower.frames, tracked.start + tracked.frames) - 1
    if b <= a:
        raise EditError("The clip to follow and the clip it sits on must overlap on the timeline.")
    return a, b


def pick(p, ids, frame: int):
    """(follower, tracked) from the chosen clips: the follower is the chosen clip on the highest video track, the
    tracked one the topmost visible video clip under it at the playhead (a chosen one first)."""
    videos = [t for t in p.video_tracks()]
    order = {t.id: i for i, t in enumerate(videos)}
    chosen = [(t, c) for t in videos for c in t.clips if c.id in set(ids)]
    if not chosen:
        raise EditError("Choose the clip that should follow something (a title or a picture) first.")
    chosen.sort(key=lambda tc: order[tc[0].id])
    ft, follower = chosen[-1]
    if not follower.start <= frame < follower.start + follower.frames:
        raise EditError("Move the playhead onto the clip that should follow, with it placed over the spot.")
    below = [(t, c) for t, c in chosen[:-1] if c.start <= frame < c.start + c.frames]
    if not below:
        for t in reversed(videos[:order[ft.id]]):
            if t.hidden:
                continue
            for c in t.clips:
                if c.start <= frame < c.start + c.frames and not c.get("disabled"):
                    below.append((t, c))
                    break
            if below:
                break
    if not below:
        raise EditError("There's no video under the clip at the playhead to follow.")
    return follower, below[-1][1]


def keys_from(follower, track: dict, at: int, width: int, height: int) -> dict:
    """{param: keys} for x and y: track = {timeline frame: (dx, dy) frame fractions moved since `at`}; the follower
    keeps its position at `at` and moves with the spot. Its other x / y keys outside the tracked frames stay."""
    from . import keys
    f0 = at - follower.start
    x0, y0 = keys.value_at(follower, "x", f0), keys.value_at(follower, "y", f0)
    span = (min(track) - follower.start, max(track) - follower.start)
    out = {}
    for param, base, axis, sign in (("x", x0, 0, width), ("y", y0, 1, -height)):
        kept = [k for k in keys.of(follower, param) if not span[0] <= k[0] <= span[1]]
        new = [(t - follower.start, round(base + d[axis] * sign, 2), "linear") for t, d in sorted(track.items())]
        out[param] = tuple(sorted(kept + new, key=lambda k: k[0]))
    return out
