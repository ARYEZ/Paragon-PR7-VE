"""A clip's speed (Resolve's Change Clip Speed and retime controls), no Qt, no MLT.

A retimed clip is still a clip from `src_in` to `src_out`, but those count **retimed frames**: frame w of the clip's
retimed media shows source frame `source_at(clip, w)`. So every edit that already works on frames (trim, blade, overwrite,
glue, dissolve handles, keyframes, fades) works on a retimed clip unchanged: a split's right half carries on from the same
retimed frame, a trim reveals the retimed handles.

The retime map lives in `props["retime"]` = ((w0, pct, s0), ...): pieces in retimed frames, each from its `w0` until the
next one's, playing from source frame `s0` at `pct` per cent (negative = backwards, 0 = a freeze frame). Each piece names
its own `s0`, so a freeze or a reversed stretch doesn't move the footage after it. No map = 100 % all the way (pieces
that put it back to that are dropped: `tidy`).

The clip's segments are the pieces seen through it (Resolve's speed points are the cuts between them). Every change
here first cuts the map at the clip's ends (`_bound`), so a segment never reaches outside the clip, changes that segment,
then moves what comes after it. The functions return how many frames longer the clip got (negative: shorter): the
project ripples or limits that (`Project.retime`).

MLT plays it (build.py): a piece at 100 % is the source itself, other speeds are MLT's `timewarp` producer (pitch kept by
rubberband when the clip's `pitch` is on), a freeze is one source frame repeated (silence on the sound)."""
from __future__ import annotations

import math

MIN, MAX = 1.0, 2000.0          # timewarp's speeds: 0.01x .. 20x
PRESETS = (10, 25, 50, 75, 100, 150, 200, 400)
UNBOUNDED = 10 ** 7             # a freeze at the end goes on as long as you like


def pieces(clip) -> list[tuple[int, float, float]]:
    return [(int(w), float(p), float(s)) for w, p, s in clip.props.get("retime") or ((0, 100.0, 0.0),)]


def retimed(clip) -> bool:
    return bool(clip.props.get("retime"))


def _index(ps, w: float) -> int:
    i = 0
    for k, (w0, _p, _s) in enumerate(ps):
        if w0 <= w:
            i = k
    return i


def _src(piece, w: float) -> float:
    w0, pct, s0 = piece
    return s0 + (w - w0) * pct / 100.0


def source_at(clip, w: float) -> float:
    """The source frame retimed frame `w` shows (may be fractional: MLT rounds it)."""
    ps = pieces(clip)
    return _src(ps[_index(ps, w)], w)


def total(clip, frames: int) -> int:
    """How many retimed frames the media (`frames` long) gives: up to where the map first runs off the source."""
    ps = pieces(clip)
    last = frames - 1 + 1e-6
    for k, (w0, pct, s0) in enumerate(ps):
        if not -1e-6 <= s0 <= last:
            return max(1, w0)
        if pct > 0:
            n = math.floor((last - s0) * 100 / pct) + 1
        elif pct < 0:
            n = math.floor((s0 + 1e-6) * 100 / -pct) + 1
        else:
            n = UNBOUNDED
        nxt = ps[k + 1][0] if k + 1 < len(ps) else None
        if nxt is None or w0 + n < nxt:
            return w0 + n
    return ps[-1][0]


def segments(clip, first: int | None = None, last: int | None = None):
    """The pieces seen through retimed frames first..last (the clip's own by default): [(a, b, pct, s_a)], a..b-1
    retimed frames, s_a the source frame at a."""
    first = clip.src_in if first is None else first
    last = clip.src_out if last is None else last
    ps = pieces(clip)
    out = []
    for k, piece in enumerate(ps):
        a = max(first, piece[0])
        b = min(last + 1, ps[k + 1][0] if k + 1 < len(ps) else last + 1)
        if a < b:
            out.append((a, b, piece[1], _src(piece, a)))
    return out


def clip_segments(clip):
    """Segments in clip frames: [(first frame, frames, pct)] for the timeline's speed bar and the status line."""
    return [(a - clip.src_in, b - a, pct) for a, b, pct, _s in segments(clip)]


def speed_at(clip, rel: int) -> float:
    ps = pieces(clip)
    return ps[_index(ps, clip.src_in + rel)][1]


def points(clip) -> list[int]:
    """The speed points: clip frames where a segment starts (not the first)."""
    return [a for a, _n, _p in clip_segments(clip)][1:]


def label(pct: float) -> str:
    if pct == 0:
        return "FREEZE"
    return f"{'-' if pct < 0 else ''}{abs(pct):g} %"


# ---------------------------------------------------------------------------------------------------------- edits
def _set(clip, ps) -> None:
    clip.props["retime"] = tuple((int(w), float(p), round(float(s), 6)) for w, p, s in ps)


def _split(ps, w: int) -> list:
    i = _index(ps, w)
    if ps[i][0] == w:
        return ps
    return ps[:i + 1] + [(w, ps[i][1], _src(ps[i], w))] + ps[i + 1:]


def _bound(clip) -> list:
    """The map cut at the clip's ends (nothing it shows changes)."""
    ps = _split(pieces(clip), clip.src_in)
    return _split(ps, clip.src_out + 1)


def tidy(clip) -> None:
    """Cuts outside the clip that change nothing (the same speed carrying straight on) go; the clip's own speed points
    stay even then (one just added has the same speed on both sides). 100 % all the way is no map."""
    out = []
    for piece in pieces(clip):
        inside = clip.src_in < piece[0] <= clip.src_out
        if out and not inside and out[-1][1] == piece[1] and abs(_src(out[-1], piece[0]) - piece[2]) < 1e-6:
            continue
        out.append(piece)
    while len(out) > 1 and out[0][0] == out[1][0]:
        out.pop(0)
    out[0] = (0, out[0][1], _src(out[0], 0))
    if len(out) == 1 and out[0][1] == 100 and abs(out[0][2]) < 1e-6:
        clip.props.pop("retime", None)
    else:
        _set(clip, out)


def _shift_after(ps, k: int, delta: int) -> list:
    return ps[:k + 1] + [(w + delta, p, s) for w, p, s in ps[k + 1:]]


def _segment(clip, rel: int):
    ps = _bound(clip)
    k = _index(ps, clip.src_in + max(0, min(clip.frames - 1, rel)))
    end = ps[k + 1][0] if k + 1 < len(ps) else clip.src_out + 1
    return ps, k, end


def _finish(clip, ps, delta: int) -> int:
    _set(clip, ps)
    clip.src_out += delta
    tidy(clip)
    return delta


def check(pct: float) -> float:
    pct = float(pct)
    if pct != 0 and not MIN <= abs(pct) <= MAX:
        raise ValueError(f"speed between {MIN:g} % and {MAX:g} %")
    return pct


def set_segment(clip, rel: int, pct: float) -> int:
    """The segment at clip frame `rel` plays at `pct` (keeping its sign: a reversed segment stays reversed). It shows the
    same footage, so it gets longer or shorter; a freeze given a speed keeps its length."""
    pct = abs(check(pct))
    ps, k, end = _segment(clip, rel)
    w0, old, s0 = ps[k]
    if pct == 0:
        return freeze_segment(clip, rel)
    new = -pct if old < 0 else pct
    n = end - w0
    if old == 0:
        m = n
    else:
        m = max(1, round(n * abs(old) / pct))
    ps[k] = (w0, new, s0)
    return _finish(clip, _shift_after(ps, k, m - n), m - n)


def reverse_segment(clip, rel: int) -> int:
    """The segment's footage backwards, same length (a freeze has nothing to reverse)."""
    ps, k, end = _segment(clip, rel)
    w0, pct, s0 = ps[k]
    if pct:
        ps[k] = (w0, -pct, _src(ps[k], end - 1))
    return _finish(clip, ps, 0)


def freeze_segment(clip, rel: int) -> int:
    """The segment holds its first frame for its length; what comes after plays as before."""
    ps, k, _end = _segment(clip, rel)
    w0, _pct, s0 = ps[k]
    ps[k] = (w0, 0.0, float(round(s0)))
    return _finish(clip, ps, 0)


def add_point(clip, rel: int) -> bool:
    """A speed point at clip frame `rel` (nothing plays differently yet). False when there's one already or `rel` is
    an end."""
    if not 0 < rel < clip.frames or rel in points(clip):
        return False
    _set(clip, _split(_bound(clip), clip.src_in + rel))
    tidy(clip)
    return True


def remove_point(clip, rel: int) -> int:
    """Take the speed point at clip frame `rel` away: the segment after it carries on at the speed of the one before."""
    if rel not in points(clip):
        return 0
    ps = _bound(clip)
    k = _index(ps, clip.src_in + rel)
    w0, pct, s0 = ps[k]
    end = ps[k + 1][0] if k + 1 < len(ps) else clip.src_out + 1
    n = end - w0
    before = ps[k - 1][1]
    if pct == 0 or before == 0:
        m = n
    else:
        m = max(1, round(n * abs(pct) / abs(before)))
    ps = _shift_after(ps, k, m - n)
    del ps[k]
    _set(clip, ps)
    clip.src_out += m - n
    tidy(clip)
    return m - n


def move_point(clip, rel: int, to: int) -> int:
    """Drag a speed point: the segment before it reaches further (or less far) at its speed, the one after starts
    later (earlier) from where that leaves it; the clip keeps its length. Returns where the point went."""
    pts = points(clip)
    if rel not in pts:
        return rel
    ps = _bound(clip)
    k = _index(ps, clip.src_in + rel)
    lo = ps[k - 1][0] - clip.src_in + 1
    hi = (ps[k + 1][0] if k + 1 < len(ps) else clip.src_out + 1) - clip.src_in - 1
    to = max(lo, min(hi, int(to)))
    w = clip.src_in + to
    ps[k] = (w, ps[k][1], _src(ps[k - 1], w))
    _set(clip, ps)
    tidy(clip)
    return to


def curve(clip) -> list[tuple[int, float]]:
    """Resolve's Retime Curve: (clip frame, source frame) at the clip's start, each speed point and its last frame."""
    out = [(0, source_at(clip, clip.src_in))]
    out += [(rel, source_at(clip, clip.src_in + rel)) for rel in points(clip)]
    out.append((clip.frames - 1, source_at(clip, clip.src_out)))
    return out


def set_point_source(clip, rel: int, value: float, last: float) -> int:
    """Drag a speed point up or down the Retime Curve: the point now shows source frame `value` (0 .. `last`, the
    media's last frame); the segment before it reaches it from where it starts, the one after leaves it for where it
    ended. Both speeds follow (ValueError past timewarp's range); the clip keeps its length. Returns 0."""
    if rel not in points(clip):
        raise ValueError("there's no speed point there")
    value = max(0.0, min(float(last), float(value)))
    ps = _bound(clip)
    k = _index(ps, clip.src_in + rel)
    w0 = ps[k][0]
    end = ps[k + 1][0] if k + 1 < len(ps) else clip.src_out + 1
    pw, _pp, s_prev = ps[k - 1]
    s_end = _src(ps[k], end)
    before = round((value - s_prev) * 100 / (w0 - pw), 4)
    after = round((s_end - value) * 100 / (end - w0), 4)
    for pct in (before, after):
        if abs(pct) < 1e-6:
            continue
        check(pct)
    ps[k - 1] = (pw, 0.0 if abs(before) < 1e-6 else before, s_prev)
    ps[k] = (w0, 0.0 if abs(after) < 1e-6 else after, value)
    _set(clip, ps)
    tidy(clip)
    return 0


RAMP_STEPS = 8                  # a ramp is this many pieces (fewer in a short segment)


def _eased(t: float) -> float:
    return t * t * (3 - 2 * t)          # smoothstep: the speed eases out of the old one and into the new


def ramp(clip, rel: int, toward: str = "in") -> int:
    """Resolve's speed ramp on the segment at clip frame `rel`: its footage, the same frames as now, split into
    RAMP_STEPS pieces whose speed eases from the previous segment's to its own ("in": a ramp into this speed) or from
    its own to the next segment's ("out"). The speed points between the pieces stay, so each can still be changed.
    Freezes and a segment with no neighbour that way are refused (ValueError). Returns the frames it grew."""
    ps, k, end = _segment(clip, rel)
    w0, pct, s0 = ps[k]
    clip_end = clip.src_out + 1
    if toward == "in":
        if w0 <= clip.src_in:
            raise ValueError("the first segment has no speed before it to ramp from: add a speed point first")
        other = ps[k - 1][1]
    else:
        if end >= clip_end:
            raise ValueError("the last segment has no speed after it to ramp to: add a speed point first")
        other = ps[k + 1][1]
    if pct == 0 or other == 0:
        raise ValueError("a freeze frame can't be ramped")
    if (pct < 0) != (other < 0):
        raise ValueError("a ramp can't turn the footage round: both speeds must run the same way")
    n = end - w0
    steps = max(1, min(RAMP_STEPS, n))
    span = n * pct / 100                       # the footage the segment shows now (signed)
    a, b = (abs(other), abs(pct)) if toward == "in" else (abs(pct), abs(other))
    part = span / steps
    new, w = [], w0
    for i in range(steps):
        aim = a + (b - a) * _eased((i + 0.5) / steps)
        frames = max(1, round(abs(part) * 100 / aim))
        # the speed that shows exactly this step's footage in whole frames, so the steps join with no skip and the
        # last one ends where the segment did (never past the source's end)
        speed = check(round(abs(part) * 100 / frames, 3))
        new.append((w, speed if pct > 0 else -speed, s0 + i * part))
        w += frames
    delta = (w - w0) - n
    rest = [(x + delta, p, s) for x, p, s in ps[k + 1:]]
    return _finish(clip, ps[:k] + new + rest, delta)


def set_clip(clip, pct: float, reverse: bool, frames: int, freeze_rel: int | None = None) -> int:
    """Change Clip Speed: the whole clip at one speed over the footage it shows now (its segments become one), or
    (`freeze_rel`) the frame at that clip frame held for the clip's length. `frames` = the media's length."""
    n = clip.frames
    if freeze_rel is not None:
        s = float(round(source_at(clip, clip.src_in + max(0, min(n - 1, freeze_rel)))))
        clip.props["retime"] = ((0, 0.0, s),)
        clip.src_in, clip.src_out = 0, n - 1
        return 0
    pct = abs(check(pct))
    if pct == 0:
        raise ValueError("a freeze holds a frame: use freeze_rel")
    ends = [source_at(clip, clip.src_in), source_at(clip, clip.src_out)]
    lo = max(0, min(frames - 1, round(min(ends))))
    hi = max(0, min(frames - 1, round(max(ends))))
    v = pct / 100
    m = max(1, round((hi - lo) / v) + 1)
    if reverse:
        clip.props["retime"] = ((0, -pct, float(frames - 1)),)
        start = round((frames - 1 - hi) / v)
    else:
        clip.props["retime"] = ((0, pct, 0.0),)
        start = round(lo / v)
    clip.src_in, clip.src_out = start, start + m - 1
    clip.src_out = min(clip.src_out, total(clip, frames) - 1)
    tidy(clip)
    return clip.frames - n


def reset(clip, frames: int) -> int:
    return set_clip(clip, 100, False, frames)
