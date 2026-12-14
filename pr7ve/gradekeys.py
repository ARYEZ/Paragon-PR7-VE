"""Grade keyframes (Resolve's COLOR page keyframes), no Qt, no MLT.

`props["grade_keys"]` = [{"at": the clip's source frame (the units of src_in, so trims and blades carry them),
"dynamic": bool, "grade": a `nodes.grade_props` dict}], sorted by "at"; `props["grade_key"]` = the key in focus. As in
versions.py, the focused key's grade is the clip's live grade (its stored copy is refreshed when the focus moves), so
the COLOR page edits whichever key is in force at the playhead. A static key holds its grade until the next key, where
the grade changes at once; a dynamic key dissolves from its grade into the next key's over the frames between them
(Resolve's dynamic keyframes). Before the first key the first key's grade plays. Fewer than two keys = no keyframes.
Every edit returns the props to set (`Project.set_props`).
"""
from __future__ import annotations

import copy

from . import nodes
from .project import EditError


def stored(clip) -> list[dict]:
    return list(clip.props.get("grade_keys") or ())


def active(clip) -> bool:
    return len(stored(clip)) >= 2


def focus(clip) -> int:
    n = len(stored(clip))
    return max(0, min(int(clip.props.get("grade_key", 0) or 0), n - 1)) if n else 0


def listing(clip) -> list[dict]:
    """The keys with the focused one's grade read live from the clip."""
    ks = copy.deepcopy(stored(clip))
    if ks:
        ks[focus(clip)]["grade"] = nodes.grade_props(clip)
    return ks


def rel(clip, key: dict) -> int:
    """A key's frame counted from the clip's first frame on the timeline."""
    return int(key["at"]) - int(clip.src_in)


def in_force(clip, at_rel: int) -> int:
    """The key whose grade the COLOR page edits at this clip frame: the last at or before it, else the first."""
    ks = stored(clip)
    i = 0
    for n, k in enumerate(ks):
        if rel(clip, k) <= at_rel:
            i = n
    return i


def _with(ks: list[dict], index: int) -> dict:
    return {"grade_keys": ks, "grade_key": index, **copy.deepcopy(ks[index]["grade"])}


def add(clip, at_rel: int, dynamic: bool = False) -> dict:
    """A key at this clip frame with the grade showing there (a key already there only changes its kind). The first
    key also puts one at the clip's first frame, so the grade before it stays as it is."""
    if not 0 <= at_rel < clip.frames:
        raise EditError("Put the playhead on the clip first.")
    ks = listing(clip)
    at = int(clip.src_in) + int(at_rel)
    live = nodes.grade_props(clip)
    if not ks:
        ks = [{"at": int(clip.src_in), "dynamic": False, "grade": copy.deepcopy(live)}]
    for n, k in enumerate(ks):
        if k["at"] == at:
            k["dynamic"] = bool(dynamic)
            return _with(ks, n)
    here = in_force(clip, at_rel) if stored(clip) else 0
    ks.append({"at": at, "dynamic": bool(dynamic), "grade": copy.deepcopy(ks[here]["grade"])})
    ks.sort(key=lambda k: k["at"])
    return _with(ks, next(n for n, k in enumerate(ks) if k["at"] == at))


def remove(clip, at_rel: int) -> dict:
    """Removes the key at this clip frame (else the one in force). With one key left the clip has no keyframes and
    keeps that key's grade."""
    ks = listing(clip)
    if not ks:
        raise EditError("This clip has no grade keyframes.")
    at = int(clip.src_in) + int(at_rel)
    n = next((i for i, k in enumerate(ks) if k["at"] == at), in_force(clip, at_rel))
    del ks[n]
    if len(ks) <= 1:
        return {"grade_keys": None, "grade_key": None, **copy.deepcopy(ks[0]["grade"])}
    return _with(ks, min(n, len(ks) - 1) if n else 0)


def clear(clip) -> dict:
    """No keyframes: the grade in focus stays."""
    if not stored(clip):
        raise EditError("This clip has no grade keyframes.")
    return {"grade_keys": None, "grade_key": None}


def follow(clip, at_rel: int) -> dict | None:
    """The props that put the key in force at this frame in focus (None when it already is): output unchanged."""
    if not stored(clip):
        return None
    n = in_force(clip, at_rel)
    if n == focus(clip):
        return None
    return _with(listing(clip), n)


def frames(clip) -> list[int]:
    """The keys' clip frames (for jumping and drawing)."""
    return [rel(clip, k) for k in stored(clip)]


def describe(clip, at_rel: int) -> str:
    ks = stored(clip)
    if not ks:
        return ""
    n = in_force(clip, at_rel)
    kind = "DYNAMIC" if ks[n].get("dynamic") else "STATIC"
    return f"KEY {n + 1}/{len(ks)} · {kind}"


def lanes(clip, head: int) -> list[tuple[dict | None, str | None]]:
    """What build.py plays: per key (grade or None = the live grade, brightness alpha keyframes counted in wrapper
    frames or None for the bottom lane). Lane i covers the ones below from key i on: at once for a static key i - 1,
    dissolving from key i - 1 to key i for a dynamic one."""
    ks = listing(clip)
    f = focus(clip)
    out = []
    for i, k in enumerate(ks):
        g = None if i == f else k["grade"]
        if i == 0:
            out.append((g, None))
            continue
        b = head + rel(clip, k)
        a = head + rel(clip, ks[i - 1]) if ks[i - 1].get("dynamic") else b - 1
        if b <= 0:
            alpha = "0=1"
        elif a < 0:                            # a dissolve already under way at the wrapper's first frame
            alpha = f"0={-a / (b - a):.6f};{b}=1"
        else:
            alpha = f"0=0;{a}=0;{b}=1" if a > 0 else f"0=0;{b}=1"
        out.append((g, alpha))
    return out
