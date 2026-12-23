"""Resolve's Render Cache, user mode (no Qt).

A clip marked "Render Cache Clip Output" (`props["cache_output"]`) gets its picture rendered once, with everything done
to it (grade and nodes, effects, speed, Dynamic Zoom, transform, crop), into a cache file; while Playback > Render
Cache is "User", the viewer plays that file instead of working the clip out every frame. Unlike Render in Place the
timeline is never changed: the cache is only a faster way to show the same picture, and DELIVER renders the clip itself.

- **Which file**: `key(p, clip_id)` hashes what decides the picture (the clip without its place on the timeline, its
  media and the file's size / time, nested compound clips, its colour group, the project's size and rate). Any change
  gives a new key, so a stale cache is never shown; the clip shows live until the new one is written.
- **Rendered**: `render` = Render in Place's encoder on `isolated` (the clip alone, opacity and composite mode left out
  and kept live, no timeline grade or blanking: those still run on the whole timeline), DNxHR HQ (ProRes 422 HQ below
  DNxHR's smallest size), `<key>.part.mov` then os.replace in `folder()` (PR7VE_CACHE, else <data>/RenderCache).
- **Played**: `swapped(p, files)` = a copy of the project where each cached clip points at its file (Render in Place's
  `swap`, opacity / composite / their keys kept); only the viewer's build uses it. A clip with a transition on either
  end keeps playing live (`has_transition`: the file holds no handles for the transition to use).
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from dataclasses import asdict
from pathlib import Path

from . import render_place
from .project import EditError, Media, Project

VERSION = 2
PROP = "cache_output"
LEFT_LIVE = ("opacity", "composite", "disabled", "clip_color", "flags", "markers", PROP)   # not in the picture rendered


def folder() -> Path:
    env = os.environ.get("PR7VE_CACHE")
    if env:
        return Path(env)
    from . import powerbins
    return powerbins.data_dir() / "RenderCache"


MODES = {"none": "None", "smart": "Smart", "user": "User"}
HEAVY_KEYS = ("nodes", "window", "qualifier", "grade_keys", "retime")


def heavy(p: Project, c) -> bool:
    """Smart mode's rule (Resolve caches what can't play live): a file clip with an effect switched on, more than one
    node, a window or qualifier, grade keyframes or a speed change. Titles, captions and nested clips stay live."""
    m = p.media.get(c.media)
    if m is None or getattr(m, "kind", "file") not in ("file", "subclip"):
        return False
    if any(e.get("on", True) for e in c.props.get("fx") or ()):
        return True
    return any(c.props.get(k) for k in HEAVY_KEYS)


def marked(p: Project, smart: bool = False) -> list[str]:
    """The clips to cache in the open timeline (video tracks, not switched off, not adjustment clips): the ones marked
    Render Cache Clip Output, and with `smart` also every `heavy` one."""
    out = []
    for t in p.video_tracks():
        for c in t.clips:
            if c.props.get("disabled") or p.is_adjustment(c):
                continue
            if c.props.get(PROP) or (smart and heavy(p, c)):
                out.append(c.id)
    return out


def set_marked(p: Project, ids, on: bool) -> int:
    """Render Cache Clip Output on / off for the chosen video clips; how many changed."""
    n = 0
    for cid in ids:
        t, c = p.find(cid)
        if t.kind != "video" or p.is_adjustment(c):
            continue
        if bool(c.props.get(PROP)) != on:
            if on:
                c.props[PROP] = True
            else:
                c.props.pop(PROP, None)
            n += 1
    if not n:
        raise EditError("Choose video clips to cache (an adjustment clip has no picture of its own).")
    return n


def _stamp(path: str) -> list:
    try:
        st = os.stat(path)
        return [path, st.st_size, st.st_mtime_ns]
    except OSError:
        return [path, None, None]


def key(p: Project, clip_id: str) -> str:
    """What decides the clip's picture, hashed: the clip (not where it sits), its media and nested insides."""
    _t, c = p.find(clip_id)
    d = asdict(c)
    d.pop("start", None)
    d.pop("id", None)
    d.pop("dissolve", None)
    d["props"] = {k: v for k, v in d["props"].items() if k not in LEFT_LIVE}
    if isinstance(d["props"].get("keys"), dict):
        d["props"]["keys"] = {k: v for k, v in d["props"]["keys"].items() if k != "opacity"}
    m = p.media.get(c.media)
    nested = m is not None and m.id in p.compounds
    if nested:                                   # a compound / multicam / timeline: whatever it holds counts
        used = {x.id: asdict(x) for x in p.media.values()}
    else:
        used = {}
        if m is not None:
            used[m.id] = asdict(m)
            if m.parent and m.parent in p.media:
                used[m.parent] = asdict(p.media[m.parent])
    files = sorted({x["path"] for x in used.values() if x.get("path") and x.get("kind") in ("file", "subclip")})
    gid = c.props.get("group")
    body = {"v": VERSION, "size": [p.width, p.height], "fps": p.fps, "clip": d, "media": used,
            "files": [_stamp(f) for f in files], "compounds": p.compounds if nested else None,
            "group": p.groups.get(gid) if gid else None}
    text = json.dumps(body, sort_keys=True, default=str)
    return hashlib.sha1(text.encode()).hexdigest()[:24]


def path_for(p: Project, clip_id: str) -> Path:
    return folder() / f"{key(p, clip_id)}.mov"


def cached(p: Project, ids=None) -> dict[str, str]:
    """{clip id: cache file} for the marked clips whose file is there."""
    out = {}
    for cid in (marked(p) if ids is None else ids):
        f = path_for(p, cid)
        if f.exists():
            out[cid] = str(f)
    return out


def missing(p: Project, smart: bool = False) -> list[str]:
    """Clips to cache still waiting for their cache file."""
    want = marked(p, smart)
    have = cached(p, want)
    return [cid for cid in want if cid not in have]


def isolated(p: Project, clip_id: str) -> Project:
    """The clip alone, as Render in Place renders it, without the timeline's own grade and blanking."""
    q = render_place.isolated(p, clip_id)
    q.timeline_grade = {}
    q.blanking = None
    q.find(clip_id)[1].props.pop(PROP, None)
    return q


def render(p: Project, clip_id: str, progress=None, stop=None) -> Path | None:
    """Write the clip's cache file; its path, or None when stopped."""
    out = path_for(p, clip_id)
    q = isolated(p, clip_id)
    if not render_place.render(q, clip_id, out, "cache", progress, stop):
        return None
    return out


def has_transition(p: Project, clip_id: str) -> bool:
    """A transition into or out of the clip needs frames past its ends, which the cache file doesn't hold: such a
    clip keeps playing live."""
    t, c = p.find(clip_id)
    return bool(c.dissolve) or any(o.dissolve and o.start == c.end for o in t.clips)


def swapped(p: Project, files: dict[str, str]) -> Project:
    """A copy of the project where each clip in `files` plays its cache file (the original is untouched)."""
    if not files:
        return p
    q = Project.from_dict(p.to_dict())
    for cid, f in files.items():
        try:
            _t, c = q.find(cid)
        except (KeyError, EditError):
            continue
        if has_transition(q, cid):
            continue
        mid = "cache:" + Path(f).stem
        q.media[mid] = Media(mid, f, Path(f).name, c.end - c.start, q.width, q.height, True, False, kind="file")
        keys = copy.deepcopy(c.props.get("keys"))
        render_place.swap(q, cid, mid)
        if isinstance(keys, dict) and "opacity" in keys:
            c.props["keys"] = {"opacity": keys["opacity"]}
        c.props.pop("rendered_from", None)
    return q


def clear() -> int:
    """Delete every cache file (Resolve's Delete Render Cache); how many went. Files still open are left."""
    n = 0
    d = folder()
    if not d.is_dir():
        return 0
    for f in d.glob("*.mov"):
        try:
            f.unlink()
            n += 1
        except OSError:
            pass
    return n
