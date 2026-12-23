"""Resolve's Trim Edit mode (T), no Qt, no MLT: ripple trim, roll, slip and slide.

Every edit works on a clip and the clips linked to it (its sound, its picture), works out the furthest it can go across
all of them (the source's handles, the neighbours, at least one frame left), and moves them all by that one amount:
a drag past a limit stops at the limit, as in Resolve. Each returns the frames actually moved (0 = nothing to do).

- `ripple_trim`: a clip's head or tail; the clip gets longer or shorter and everything after it on every unlocked track
  moves with it (Resolve's trim mode keeps sync across tracks; a locked track stays, as in Resolve). Trimming the
  head keeps the clip where it starts: what changes is which frame it starts with.
- `roll`: the cut between two touching clips moves; the left one's tail and the right one's head change together,
  nothing else moves.
- `slip`: the same place and length, another part of the source (src_in / src_out move together).
- `slide`: the clip moves along the track with its content; the clip before gets longer or shorter at its tail, the one
  after at its head (or the gap there does), so the timeline's length doesn't change.

`edit_at(project, track_id, frame)` finds the edit point a click or a key means: (left clip, right clip) at a cut, either
None for an edge next to a gap.
"""
from __future__ import annotations

from .project import EditError

BIG = 10 ** 9


def _group(p, clip_id: str):
    ids = p.linked([clip_id])
    group = [p.find(i) for i in ids]
    for t, _c in group:
        p._writable(t)
    return group


def _head_room(p, c) -> tuple[int, int]:
    """How far src_in may move: (earliest, latest) as deltas."""
    lo = -BIG if p.media[c.media].still else -c.src_in
    return lo, c.frames - 1


def _tail_room(p, c) -> tuple[int, int]:
    """How far src_out may move: (earliest, latest) as deltas."""
    hi = BIG if p.media[c.media].still else p.span(c) - 1 - c.src_out
    return -(c.frames - 1), hi


def _clamp(limit: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, limit))


# ---------------------------------------------------------------------- ripple trim
def ripple_trim(p, clip_id: str, edge: str, delta: int) -> int:
    """Move a clip's head ("in") or tail ("out") `delta` frames in its source; later clips on every unlocked track
    move with the change in length. The clip keeps its start either way."""
    group = _group(p, clip_id)
    ids = {c.id for _t, c in group}
    point = max(c.end for _t, c in group)            # the old end: what's at or after it moves
    limit = delta
    for _t, c in group:
        lo, hi = _head_room(p, c) if edge == "in" else _tail_room(p, c)
        limit = _clamp(limit, lo, hi)
    shift = -limit if edge == "in" else limit        # how far everything after moves
    if shift < 0:                                    # moving earlier: nothing may run into what stays
        own = {t.id for t, _c in group}
        for t in p.tracks:
            if not (p.ripples(t) or t.id in own):
                continue
            moving = [c for c in t.clips if c.id not in ids and c.start >= point]
            if not moving or any(c.id in ids for c in t.clips):
                continue                             # the trimmed clip's track: it shrinks as much as they move
            staying_end = max([c.end for c in t.clips if c.start < point] + [0])
            room = min(c.start for c in moving) - staying_end
            shift = max(shift, -room)
        limit = -shift if edge == "in" else shift
    if not limit:
        return 0
    for _t, c in group:
        if edge == "in":
            c.src_in += limit
            p.fit_sound(c, limit)
        else:
            c.src_out += limit
            p.fit_sound(c)
        c.dissolve = min(c.dissolve, c.frames)
    own = {t.id for t, _c in group}
    from . import markers
    markers.note_ripple(p, point, shift)
    for t in p.tracks:
        if not (p.ripples(t) or t.id in own):
            continue
        for c in t.clips:
            if c.id not in ids and c.start >= point:
                c.start += shift
        t.sort()
    return limit


# ---------------------------------------------------------------------- roll
def pairs_at_cut(p, left_id: str, right_id: str) -> list[tuple]:
    """(left, right) on each track where the left clip's linked clips meet the right clip's linked clips at the same
    frame: rolling a cut rolls its sound's cut too when they line up."""
    _t, left = p.find(left_id)
    _t, right = p.find(right_id)
    if left.end != right.start:
        raise EditError("those clips don't meet at a cut")
    lefts = {p.find(i)[0].id: p.find(i)[1] for i in p.linked([left_id])}
    rights = {p.find(i)[0].id: p.find(i)[1] for i in p.linked([right_id])}
    out = []
    for tid, a in lefts.items():
        b = rights.get(tid)
        if b is not None and a.end == b.start == left.end:
            out.append((a, b))
    return out


def roll(p, left_id: str, right_id: str, delta: int) -> int:
    pairs = pairs_at_cut(p, left_id, right_id)
    for a, _b in pairs:
        p._writable(p.find(a.id)[0])
    limit = delta
    for a, b in pairs:
        limit = _clamp(limit, *_tail_room(p, a))
        lo, hi = _head_room(p, b)
        limit = _clamp(limit, lo, hi)
    if not limit:
        return 0
    for a, b in pairs:
        a.src_out += limit
        p.fit_sound(a)
        b.start += limit
        b.src_in += limit
        p.fit_sound(b, limit)
        b.dissolve = min(b.dissolve, b.frames)
    return limit


# ---------------------------------------------------------------------- slip
def slip(p, clip_id: str, delta: int) -> int:
    group = _group(p, clip_id)
    limit = delta
    for _t, c in group:
        if p.media[c.media].still or p.is_title(c):
            raise EditError("a still has nothing to slip")
        limit = _clamp(limit, -c.src_in, p.span(c) - 1 - c.src_out)
    if not limit:
        return 0
    for _t, c in group:
        c.src_in += limit
        c.src_out += limit
    return limit


# ---------------------------------------------------------------------- slide
def _neighbours(t, c):
    before = max((x for x in t.clips if x is not c and x.end <= c.start), key=lambda x: x.end, default=None)
    after = min((x for x in t.clips if x is not c and x.start >= c.end), key=lambda x: x.start, default=None)
    return before, after


def slide(p, clip_id: str, delta: int) -> int:
    """Move the clip `delta` frames; a touching clip before gives or takes frames at its tail, one after at its head;
    a gap on either side takes up the change instead (it can't go below nothing)."""
    group = _group(p, clip_id)
    limit = delta
    plan = []
    for t, c in group:
        before, after = _neighbours(t, c)
        touch_before = before is not None and before.end == c.start
        touch_after = after is not None and after.start == c.end
        # earliest: the clip before can shrink to a frame, or the gap before closes (the start of the track at most)
        if touch_before:
            lo = _tail_room(p, before)[0]
        else:
            lo = -(c.start - (before.end if before is not None else 0))
        # latest: the clip after can shrink to a frame, or the gap after closes (an open end: no limit)
        if touch_after:
            hi = _head_room(p, after)[1]
        else:
            hi = BIG if after is None else after.start - c.end
        # and the neighbours that grow need source for it
        if touch_before:
            hi = min(hi, _tail_room(p, before)[1])
        if touch_after:
            lo = max(lo, _head_room(p, after)[0])
        limit = _clamp(limit, lo, hi)
        plan.append((c, before if touch_before else None, after if touch_after else None))
    if not limit:
        return 0
    for c, before, after in plan:
        c.start += limit
        if before is not None:
            before.src_out += limit
            p.fit_sound(before)
        if after is not None:
            after.start += limit
            after.src_in += limit
            p.fit_sound(after, limit)
            after.dissolve = min(after.dissolve, after.frames)
    for t, _c in group:
        t.sort()
    return limit


# ---------------------------------------------------------------------- the edit point under a click
def edit_at(p, track_id: str, frame: int) -> tuple:
    """(left, right) clips meeting at `frame` on a track; either is None at an edge beside a gap; (None, None) when
    no clip starts or ends there."""
    t = next(x for x in p.tracks if x.id == track_id)
    left = next((c for c in t.clips if c.end == frame), None)
    right = next((c for c in t.clips if c.start == frame), None)
    return left, right


# ---------------------------------------------------------------------- a chosen edit, as the window keeps it
# {"mode": "ripple", "clip": id, "edge": "in" | "out"} | {"mode": "roll", "left": id, "right": id}
# | {"mode": "slip" | "slide", "clip": id}
LABELS = {"ripple": "Ripple trim", "roll": "Roll", "slip": "Slip", "slide": "Slide", "multi": "Trim edits"}


def parts(sel: dict | None) -> list[dict]:
    """The single edits a choice holds (a "multi" choice: Resolve's Ctrl+click on several edit points)."""
    if not sel:
        return []
    return list(sel["sels"]) if sel["mode"] == "multi" else [sel]


def same(a: dict, b: dict) -> bool:
    return a == b


def with_edit(sel: dict | None, extra: dict | None) -> dict | None:
    """Ctrl+click: `extra` added to the choice, or taken out when it's already there (one left = a plain choice)."""
    if extra is None:
        return sel
    have = parts(sel)
    kept = [s for s in have if not same(s, extra)]
    if len(kept) == len(have):
        kept.append(extra)
    if not kept:
        return None
    return kept[0] if len(kept) == 1 else {"mode": "multi", "sels": kept}


def _apply_multi(p, sels: list[dict], n: int) -> int:
    """Every edit by the same amount, so they stay in step: the most every one of them can go, tried on a copy
    first (one at its limit holds the others back)."""
    trial = type(p).from_dict(p.to_dict())
    k = n
    for s in sels:
        done = apply(trial, s, k)
        k = done if abs(done) < abs(k) else k
        if not k:
            return 0
    for s in sels:
        apply(p, s, k)
    return k


def apply(p, sel: dict, n: int) -> int:
    """The chosen edit moved `n` frames to the right (a drag, or , / . ). Slipping right shows earlier frames (the
    picture moves with the pointer, as in Resolve)."""
    mode = sel["mode"]
    if mode == "multi":
        return _apply_multi(p, sel["sels"], n)
    if mode == "ripple":
        return ripple_trim(p, sel["clip"], sel["edge"], n)
    if mode == "roll":
        return roll(p, sel["left"], sel["right"], n)
    if mode == "slip":
        return -slip(p, sel["clip"], -n)
    return slide(p, sel["clip"], n)


def edit_frame(p, sel: dict) -> int | None:
    """Where a chosen edit point is on the timeline (None for slip / slide: a whole clip); a multi choice: its first."""
    if sel["mode"] == "multi":
        return edit_frame(p, sel["sels"][0])
    if sel["mode"] == "roll":
        return p.find(sel["left"])[1].end
    if sel["mode"] == "ripple":
        c = p.find(sel["clip"])[1]
        return c.start if sel["edge"] == "in" else c.end
    return None


def still_there(p, sel: dict | None) -> bool:
    """Whether a chosen edit still exists after other edits (Undo, a delete)."""
    if not sel:
        return False
    if sel["mode"] == "multi":
        return all(still_there(p, s) for s in sel["sels"])
    try:
        if sel["mode"] == "roll":
            return p.find(sel["left"])[1].end == p.find(sel["right"])[1].start
        p.find(sel["clip"])
        return True
    except (KeyError, StopIteration):
        return False


def nearest(p, frame: int) -> dict | None:
    """Resolve's V: the edit point nearest `frame` on the first video track with clips (else the first track with any):
    a roll at a cut, a ripple at an edge beside a gap."""
    tracks = [t for t in p.tracks if t.kind == "video" and t.clips] or [t for t in p.tracks if t.clips]
    if not tracks:
        return None
    t = tracks[0]
    at = min({x for c in t.clips for x in (c.start, c.end)}, key=lambda f: (abs(f - frame), f))
    left, right = edit_at(p, t.id, at)
    if left is not None and right is not None:
        return {"mode": "roll", "left": left.id, "right": right.id}
    if right is not None:
        return {"mode": "ripple", "clip": right.id, "edge": "in"}
    return {"mode": "ripple", "clip": left.id, "edge": "out"}


def toggle_side(p, sel: dict) -> dict:
    """Resolve's U at a cut: the left clip's tail, then both (roll), then the right clip's head (each edit of a multi
    choice alike)."""
    if sel["mode"] == "multi":
        return {"mode": "multi", "sels": [toggle_side(p, s) for s in sel["sels"]]}
    if sel["mode"] == "roll":
        return {"mode": "ripple", "clip": sel["right"], "edge": "in"}
    if sel["mode"] != "ripple":
        return sel
    t, c = p.find(sel["clip"])
    at = c.start if sel["edge"] == "in" else c.end
    left, right = edit_at(p, t.id, at)
    if left is None or right is None:
        return sel
    if sel["edge"] == "out":
        return {"mode": "roll", "left": left.id, "right": right.id}
    return {"mode": "ripple", "clip": left.id, "edge": "out"}
