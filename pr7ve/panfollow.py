"""Resolve 19's IntelliTrack audio panning, no Qt, no MLT: a clip's sound panned to follow its picture.

Where the sound comes from on screen: the middle of the clip's tracked power window (node 01's window, tracked on the
COLOR page) when it has one, else the middle of the picture as the Transform places it (zoom, position and their
keyframes, and Match Move's keys). Its left / right place, -1 (left edge) .. 1 (right edge) times WIDTH %, becomes
the linked audio clips' Pan keyframes: sampled every STEP frames and kept only where the line between the kept ones
would be more than THIN off."""
from __future__ import annotations

from . import keys, nodes, onscreen
from .project import EditError

STEP = 4
THIN = 0.02


def screen_x(p, clip, rel: int) -> float:
    """Where the clip's sound sits at its frame `rel`: -1 (left edge) .. 1 (right edge)."""
    w, h = p.width, p.height
    _corners, (cx, _cy) = onscreen.box(clip, clip.start + rel, w, h)
    win = nodes.window_of(clip.props.get("window"))
    if win is not None and nodes.tracked(win):
        z, _zy = keys.zoom_xy(clip, rel)
        cx += (nodes.at_frame(win, rel)["x"] - 0.5) * w * z
    return max(-1.0, min(1.0, (cx - w / 2) / (w / 2)))


def thin(points: list[tuple[int, float]]) -> list[tuple[int, float]]:
    """Points kept where a straight line between the kept neighbours would miss by more than THIN."""
    if len(points) <= 2:
        return points
    kept = [points[0]]
    for i in range(1, len(points) - 1):
        (f0, v0), (f1, v1) = kept[-1], points[i + 1]
        f, v = points[i]
        guess = v0 + (v1 - v0) * (f - f0) / max(1, f1 - f0)
        if abs(guess - v) > THIN:
            kept.append(points[i])
    kept.append(points[-1])
    return kept


def plan(p, video_id: str, width: float = 100.0) -> list[tuple[int, float]]:
    """[(frame of the video clip, pan)], thinned."""
    _t, c = p.find(video_id)
    k = max(0.0, min(100.0, width)) / 100
    frames = list(range(0, c.frames, STEP))
    if frames[-1] != c.frames - 1:
        frames.append(c.frames - 1)
    return thin([(f, round(screen_x(p, c, f) * k, 4)) for f in frames])


def apply(p, video_id: str, width: float = 100.0) -> list[str]:
    """The video clip's linked audio clips pan to follow it (their Pan keys replaced); returns their ids.
    EditError when it isn't a video clip or has no linked sound."""
    try:
        t, c = p.find(video_id)
    except KeyError:
        raise EditError("That clip isn't on the timeline.") from None
    if t.kind != "video":
        raise EditError("Choose the video clip whose sound should follow it.")
    sounds = [i for i in p.linked([video_id]) if i != video_id and p.find(i)[0].kind == "audio"]
    if not sounds:
        raise EditError("The clip has no linked sound to pan.")
    points = plan(p, video_id, width)
    done = []
    for i in sounds:
        at, a = p.find(i)
        p._writable(at)
        mine = []
        for f, v in points:
            rel = c.start + f - a.start
            if 0 <= rel < a.frames:
                mine.append((rel, v, "linear"))
        ks = dict(a.props.get("keys") or {})
        if len({v for _f, v, _e in mine}) <= 1:              # it never moves: a plain Pan setting
            ks.pop("pan", None)
            a.props["pan"] = mine[0][1] if mine else 0.0
        else:
            ks["pan"] = tuple(mine)
        if ks:
            a.props["keys"] = ks
        else:
            a.props.pop("keys", None)
        done.append(i)
    return done
