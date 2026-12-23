"""Resolve's Remote Grades (no Qt, no MLT): a clip set to use its remote grade shares one grade with every other clip
of the same file that uses it, in every timeline of the project (the open one, the stored ones, compound and
multicam insides). Clips left local keep their own grade, as before.

`props["remote_grade"]` = True marks such a clip. Switching it on takes the grade another remote clip of that file
already has (Resolve shows the remote grade); with none, the clip's own grade becomes the remote one. After that any
grade change on a remote clip (`Project.set_props` calls `follow`) is copied to the others."""
from __future__ import annotations

import copy

from . import nodes
from .project import EditError, GRADE

KEY = "remote_grade"
GRADE_KEYS = frozenset(GRADE) | {"window", "qualifier", "nodes"}
VERSION_KEYS = ("versions", "version")     # Remote Versions: a remote clip's versions are its file's too
FOLLOW_KEYS = GRADE_KEYS | set(VERSION_KEYS)


class _Stored:
    """A clip dict from a stored timeline / compound, read like a Clip for nodes.grade_props."""

    def __init__(self, d: dict):
        self.d = d
        self.props = d.setdefault("props", {})
        self.media = d.get("media")
        self.id = d.get("id")

    def get(self, key, default=None):
        if key in self.props:
            return self.props[key]
        return GRADE.get(key, default)


def clips_everywhere(p):
    """Every video clip in the project: live Clip objects of the open timeline, then _Stored ones."""
    for t in p.tracks:
        if t.kind == "video":
            yield from t.clips
    for inside in list(p.compounds.values()) + list(p.stack):
        if not isinstance(inside, dict):
            continue
        for t in inside.get("tracks", []):
            if isinstance(t, dict) and t.get("kind") == "video":
                for c in t.get("clips", []):
                    if isinstance(c, dict):
                        yield _Stored(c)


def is_remote(clip) -> bool:
    return bool(clip.props.get(KEY))


def others(p, clip) -> list:
    """The other clips of the same file using the remote grade."""
    return [c for c in clips_everywhere(p) if c.media == clip.media and c.id != clip.id and is_remote(c)]


def _copy(src, dst) -> bool:
    g = nodes.grade_props(src)
    changed = any(dst.props.get(k, GRADE.get(k)) != v for k, v in g.items())
    for k, v in g.items():
        dst.props[k] = copy.deepcopy(v)
    for k in VERSION_KEYS:                    # the versions list and the one shown, as Resolve's Remote Versions
        if k in src.props:
            if dst.props.get(k) != src.props[k]:
                changed = True
            dst.props[k] = copy.deepcopy(src.props[k])
        elif k in dst.props:
            del dst.props[k]
            changed = True
    return changed


def follow(p, clip) -> int:
    """After `clip`'s grade changed: the other remote clips of its file take it. Returns how many changed."""
    if not is_remote(clip):
        return 0
    return sum(_copy(clip, c) for c in others(p, clip))


def set_remote(p, ids, on: bool) -> int:
    """Use Remote / Local Grade for the given clips (titles / adjustment clips refused); returns how many changed."""
    targets = []
    for i in ids:
        t, c = p.find(i)
        if t.kind != "video" or c.media not in p.media or p.media[c.media].kind not in ("file", "subclip"):
            continue
        targets.append(c)
    if not targets:
        raise EditError("Remote grades are for video clips of files.")
    n = 0
    for c in targets:
        if is_remote(c) == bool(on):
            continue
        if on:
            ahead = others(p, c)
            c.props[KEY] = True
            if ahead:
                _copy(ahead[0], c)
        else:
            c.props.pop(KEY, None)
        n += 1
    return n
