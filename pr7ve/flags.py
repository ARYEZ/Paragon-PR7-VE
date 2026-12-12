"""Resolve's clip flags (Mark > Add Flag, G): small coloured marks a clip can carry several of, beside its one clip
colour ("needs a fix", "approved" ...). No Qt, no MLT.

A clip's flags live in `props["flags"]` as colour names in `COLORS`' order (the family's eight, as markers and clip
colours), so every edit (move, blade, copy / paste, Undo, the .pr7ve file) carries them. A flag goes on a clip's whole
linked group (picture and sound are one clip in Resolve's eyes)."""
from __future__ import annotations

from .edits import CLIP_COLORS, EditError, _clips
from .project import Project

COLORS = CLIP_COLORS
DEFAULT = "pink"


def of(clip) -> list[str]:
    """The clip's flags, in COLORS' order."""
    return [c for c in COLORS if c in clip.props.get("flags", ())]


def _group(p: Project, clip_ids) -> list:
    found = [c.id for _t, c in _clips(p, clip_ids)]
    return [p.find(i)[1] for i in p.linked(found)] if found else []


def _store(clip, wanted) -> None:
    keep = [c for c in COLORS if c in wanted]
    if keep:
        clip.props["flags"] = keep
    else:
        clip.props.pop("flags", None)


def toggle(p: Project, clip_ids, color: str = DEFAULT) -> bool:
    """G / Mark > Add Flag: put the flag on the clips; when every one already carries it, take it off (Resolve's flag
    keys switch). Returns True when the flag is now on."""
    if color not in COLORS:
        raise EditError(f"There's no flag colour called {color}.")
    clips = _group(p, clip_ids)
    if not clips:
        raise EditError("Choose the clips to flag first.")
    on = not all(color in of(c) for c in clips)
    for c in clips:
        wanted = set(of(c))
        (wanted.add if on else wanted.discard)(color)
        _store(c, wanted)
    return on


def clear(p: Project, clip_ids, color: str | None = None) -> None:
    """Mark > Clear Flags: one colour, or every flag (None)."""
    clips = _group(p, clip_ids)
    if not clips:
        raise EditError("Choose the clips whose flags to clear first.")
    for c in clips:
        _store(c, set() if color is None else set(of(c)) - {color})


def flagged(p: Project, color: str | None = None) -> list[str]:
    """The clips of the open timeline carrying that flag (None = any flag), for Select Clips with Flag."""
    return [c.id for t in p.tracks if not t.locked for c in t.clips
            if (of(c) if color is None else color in of(c))]
