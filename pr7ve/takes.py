"""Resolve's Take Selector (no Qt, no MLT): a timeline clip can hold alternative takes and show one at a time.

props["takes"] = [{"media": media id, "src_in": first source frame}, ...], props["take"] = the index shown. The first
take is the clip as it was when the first alternative was added. Switching keeps the clip's place and length: the
new take starts at its own remembered In (moved earlier when it would run past the take's end). Linked clips that
played the same file (its sound) switch with it."""
from __future__ import annotations

from .project import EditError
from . import speed

KINDS = ("file", "subclip")


def of(clip) -> list[dict]:
    return [dict(t) for t in clip.props.get("takes") or []]


def shown(clip) -> int:
    return int(clip.props.get("take", 0)) if of(clip) else 0


def _clip(p, clip_id):
    t, c = p.find(clip_id)
    if c is None:
        raise EditError("That clip is no longer on the timeline.")
    if t.kind != "video" and t.kind != "audio":
        raise EditError("Captions have no takes.")
    if speed.retimed(c):
        raise EditError("Takes can't be used on a clip with a speed change.")
    return t, c


def _check(p, c, mid, src_in):
    m = p.media.get(mid)
    if m is None or m.kind not in KINDS:
        raise EditError("Only video or sound files can be takes.")
    if not m.still and src_in + c.frames > m.frames:
        raise EditError(f"{m.name} is shorter than the clip ({c.frames} frames).")
    return m


def add(p, clip_id: str, media_id: str, src_in: int = 0) -> int:
    """Adds a take to the clip and returns its index (the clip keeps showing what it showed)."""
    t, c = _clip(p, clip_id)
    m = _check(p, c, media_id, 0)
    if t.kind == "video" and not m.video:
        raise EditError(f"{m.name} has no picture to use as a take.")
    if t.kind == "audio" and not m.audio:
        raise EditError(f"{m.name} has no sound to use as a take.")
    lst = of(c) or [{"media": c.media, "src_in": c.src_in}]
    lst.append({"media": media_id, "src_in": max(0, int(src_in))})
    c.props["takes"] = lst
    c.props.setdefault("take", 0)
    return len(lst) - 1


def _place(p, c, mid, src_in):
    m = p.media[mid]
    n = c.frames
    if not m.still:
        src_in = max(0, min(src_in, m.frames - n))
    c.media, c.src_in, c.src_out = mid, src_in, src_in + n - 1


def select(p, clip_id: str, index: int) -> None:
    """Shows take `index`; the take left remembers its In (a slip while it showed is kept)."""
    t, c = _clip(p, clip_id)
    lst = of(c)
    if not lst:
        raise EditError("This clip has no other takes.")
    if not 0 <= index < len(lst):
        raise EditError("There's no such take.")
    old = shown(c)
    lst[old]["src_in"] = c.src_in
    new = lst[index]
    _check(p, c, new["media"], 0)
    followers = [p.find(i)[1] for i in p.linked([c.id]) if i != c.id]
    followers = [x for x in followers if x.media == c.media]
    for x in followers:
        mt = p.find(x.id)[0]
        m = p.media[new["media"]]
        if (mt.kind == "audio" and not m.audio) or (mt.kind == "video" and not m.video):
            raise EditError(f"{m.name} has no {'sound' if mt.kind == 'audio' else 'picture'} for the linked clip.")
    shift = new["src_in"] - c.src_in
    _place(p, c, new["media"], new["src_in"])
    for x in followers:
        _place(p, x, new["media"], x.src_in + shift)
    c.props["takes"] = lst
    c.props["take"] = index


def step(p, clip_id: str, delta: int) -> int:
    c = p.find(clip_id)[1]
    lst = of(c) if c is not None else []
    if len(lst) < 2:
        raise EditError("This clip has no other takes.")
    i = (shown(c) + delta) % len(lst)
    select(p, clip_id, i)
    return i


def finalize(p, clip_id: str) -> None:
    """Resolve's Finalize Take: the take shown stays, the others are forgotten."""
    c = p.find(clip_id)[1]
    if c is None or not of(c):
        raise EditError("This clip has no takes to finalize.")
    c.props.pop("takes", None)
    c.props.pop("take", None)


def label(p, clip) -> str:
    """"TAKE 2/3" for a clip with takes, else ""."""
    lst = of(clip)
    return f"TAKE {shown(clip) + 1}/{len(lst)}" if lst else ""
