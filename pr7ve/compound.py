"""Compound clips (Resolve's), no Qt, no MLT.

A compound clip is media of kind "compound" whose inside is a timeline of its own: `project.compounds[media_id]` =
{"tracks": [track dicts, as the .pr7ve file keeps them], "markers": {...}}. Its clips use the project's media like any
other, so they can hold compound clips too. On the timeline it is an ordinary clip (a picture clip and a sound clip,
linked): move, trim, blade, transitions, grades and Undo work unchanged; build.py plays its inside as a nested
timeline.

- `make` (New Compound Clip): the chosen clips (and what's linked to them) leave their tracks and come back as one
  clip from the first chosen frame to the last, on the lowest video track and the lowest audio track they used. Gaps
  between them are kept inside. Captions stay outside (subtitle tracks are the timeline's).
- `decompose` (Decompose in Place): the clips inside come back where the compound clip is, cut to the part of it the
  timeline shows, its first video track onto the compound clip's track and the ones above it upwards (audio likewise
  downwards), with new ids.
- `open_inside` / `close` (Open in Timeline, back to the timeline it came from): the project's tracks and markers are
  swapped with the compound's, the outer ones kept in `project.stack`; so every edit, the viewer and Undo work inside
  as they do outside. Closing writes the inside back, sets the media's length, and cuts clips of it that now run past
  its end.
- `check_placeable`: a compound clip can't go inside itself (directly or through another compound clip).
- `outermost`: a copy of the project as its outermost timeline (DELIVER renders that, wherever the editor is).
"""
from __future__ import annotations

from dataclasses import replace

from .project import Clip, EditError, Media, Project, Track, track_dict, track_from

KIND = "compound"
NESTED = ("compound", "timeline", "multicam")   # media whose inside is a timeline (timelines.py; multicam.py: angles)


# ---------------------------------------------------------------------- reading
def is_compound(p: Project, media_id: str) -> bool:
    m = p.media.get(media_id)
    return m is not None and m.kind in NESTED


def tracks_of(p: Project, media_id: str) -> list[Track]:
    return [track_from(t) for t in p.compounds[media_id]["tracks"]]


def inside(p: Project, media_id: str) -> Project:
    """A project whose timeline is the compound clip's inside (the same media, size and rate): what build.py plays."""
    q = Project(p.width, p.height, p.fps, p.name)
    q.media, q.compounds, q.bins = p.media, p.compounds, p.bins
    q.tracks = tracks_of(p, media_id)
    q.markers = {int(k): v for k, v in p.compounds[media_id].get("markers", {}).items()}
    return q


def contains(p: Project, media_id: str, target: str, seen=None) -> bool:
    """Whether the compound clip `media_id` holds `target` anywhere inside (through other compound clips too)."""
    seen = set() if seen is None else seen
    if media_id in seen or media_id not in p.compounds:
        return False
    seen.add(media_id)
    for t in p.compounds[media_id]["tracks"]:
        for c in t["clips"]:
            if c["media"] == target or contains(p, c["media"], target, seen):
                return True
    return False


def open_media(p: Project) -> list[str]:
    """The compound clips open, outermost first (the editor is inside the last)."""
    return [s["media"] for s in p.stack]


def check_placeable(p: Project, media_id: str) -> None:
    for mid in [p.timeline] + open_media(p):
        if media_id == mid or contains(p, media_id, mid):
            raise EditError(f"{p.media[media_id].name} can't go inside itself")


def path(p: Project) -> list[str]:
    """The breadcrumb's names: the timeline, then each compound clip opened inside it."""
    first = p.media[p.timeline].name if p.timeline in p.media else p.name
    return [first] + [p.media[m].name for m in open_media(p)]


# ---------------------------------------------------------------------- New Compound Clip
def _new_name(p: Project) -> str:
    names = {m.name for m in p.media.values()}
    n = 1
    while f"Compound Clip {n}" in names:
        n += 1
    return f"Compound Clip {n}"


def make(p: Project, clip_ids, name: str | None = None) -> list[Clip]:
    """The chosen clips and their linked ones as one compound clip; returns its clips (picture, sound)."""
    ids = p.linked(clip_ids)
    if not ids:
        raise EditError("choose the clips to put in the compound clip first")
    found = [p.find(i) for i in ids]
    if any(t.kind == "subtitle" for t, _c in found):
        raise EditError("captions stay on the timeline: leave them out of the compound clip")
    for t, _c in found:
        p._writable(t)
    chosen = {c.id for _t, c in found}
    a = min(c.start for _t, c in found)
    b = max(c.end for _t, c in found)
    used = [t for t in p.tracks if any(c.id in chosen for c in t.clips)]
    vused = [t for t in p.video_tracks() if t in used]
    aused = [t for t in p.audio_tracks() if t in used]
    # where the compound clip goes must hold nothing else between the first and the last chosen frame
    for t in (vused[:1] + aused[:1]):
        other = next((c for c in t.clips if c.id not in chosen and c.start < b and c.end > a), None)
        if other is not None:
            raise EditError(f"{p.media[other.media].name} on {t.name} sits between the chosen clips: choose it too, "
                            "or move it")
    inner = []
    for kind, tracks in (("video", vused), ("audio", aused)):
        for n, t in enumerate(tracks, 1):
            clips = []
            for c in t.clips:
                if c.id not in chosen:
                    continue
                before = next((x for x in t.clips if x.end == c.start), None)
                d = replace(c, start=c.start - a, props=dict(c.props))
                if before is None or before.id not in chosen:
                    d.dissolve = 0                       # its transition came from a clip that stays outside
                clips.append(d)
            inner.append(Track(f"{kind[0]}{n}", kind, f"{kind[0].upper()}{n}", clips, props=dict(t.props)
                               if kind == "audio" else {}))
    for t in used:
        t.clips = [c for c in t.clips if c.id not in chosen]
    mid = p.new_id("m")
    p.compounds[mid] = {"tracks": [track_dict(t) for t in inner], "markers": {}}
    p.media[mid] = Media(mid, "", name or _new_name(p), b - a, p.width, p.height, video=bool(vused),
                         audio=bool(aused), kind=KIND)
    link = p.new_id("l") if vused and aused else None
    made = []
    for t in (vused[:1] + aused[:1]):
        c = Clip(p.new_id("c"), mid, a, 0, b - a - 1, link)
        t.clips.append(c)
        t.sort()
        made.append(c)
    return made


# ---------------------------------------------------------------------- Decompose in Place
def decompose(p: Project, clip_id: str) -> list[str]:
    """The compound clip's inside back on the timeline in its place; returns the clips put back."""
    _t, c = p.find(clip_id)
    if not is_compound(p, c.media):
        raise EditError("that isn't a compound clip")
    group = [p.find(i) for i in p.linked([clip_id])]
    group = [(t, x) for t, x in group if x.media == c.media]
    for t, _x in group:
        p._writable(t)
    q = inside(p, c.media)
    first, end = c.src_in, c.src_out + 1
    q.blade(first, {t.id for t in q.tracks})
    q.blade(end, {t.id for t in q.tracks})
    offset = c.start - c.src_in
    targets = {}
    for t, x in group:
        same = [y for y in p.tracks if y.kind == t.kind]
        base = same.index(t)
        inner = [y for y in q.tracks if y.kind == t.kind]
        for n, it in enumerate(inner):
            while len(same) <= base + n:
                same.append(p.add_track(t.kind))
            targets[it.id] = same[base + n]
    for t, x in group:
        t.clips.remove(x)
    links: dict[str, str] = {}
    out = []
    for it in q.tracks:
        to = targets.get(it.id)
        if to is None:                                    # e.g. sound inside a compound clip placed picture only
            continue
        p._writable(to)
        for x in it.clips:
            if x.start < first or x.end > end:
                continue
            link = None
            if x.link:
                link = links.setdefault(x.link, p.new_id("l"))
            y = replace(x, id=p.new_id("c"), start=x.start + offset, link=link, props=dict(x.props))
            if x.start == first:
                y.dissolve = 0
            p.clear(to, y.start, y.end)
            to.clips.append(y)
            to.sort()
            out.append(y.id)
    return out


# ---------------------------------------------------------------------- opening one, closing it
def open_inside(p: Project, media_id: str, at: int = 0) -> None:
    """Edit the compound clip's inside: the timeline becomes its tracks (the outer ones wait in the stack). `at` is
    the playhead to come back to."""
    if not is_compound(p, media_id) or media_id not in p.compounds:
        raise EditError("that isn't a compound clip")
    if media_id in open_media(p):
        raise EditError("that compound clip is open already")
    p.stack.append({"media": media_id, "tracks": [track_dict(t) for t in p.tracks],
                    "markers": {str(k): v for k, v in p.markers.items()}, "at": int(at)})
    q = inside(p, media_id)
    p.tracks, p.markers = q.tracks, q.markers
    for kind in ("video", "audio"):                       # somewhere to edit both kinds
        if not any(t.kind == kind for t in p.tracks):
            p.add_track(kind)


def close(p: Project) -> int | None:
    """Back to the timeline the open compound clip came from (its inside written back); returns the playhead kept
    for it, None when no compound clip is open."""
    if not p.stack:
        return None
    top = p.stack.pop()
    mid = top["media"]
    p.compounds[mid] = {**p.compounds.get(mid, {}),       # a multicam clip's angle names stay
                        "tracks": [track_dict(t) for t in p.tracks if t.clips or t.kind != "subtitle"],
                        "markers": {str(k): v for k, v in p.markers.items()}}
    m = p.media[mid]
    m.frames = max(1, p.length)
    m.video = any(t.kind == "video" and t.clips for t in p.tracks) or not any(t.clips for t in p.tracks)
    m.audio = any(t.kind == "audio" and t.clips for t in p.tracks)
    p.tracks = [track_from(t) for t in top["tracks"]]
    p.markers = {int(k): v for k, v in top["markers"].items()}
    fit(p, mid)
    return top.get("at", 0)


def _fit_tracks(tracks: list[Track], mid: str, n: int) -> bool:
    changed = False
    for t in tracks:
        for c in t.clips:
            if c.media == mid and c.src_out >= n:
                c.src_out = n - 1
                c.src_in = min(c.src_in, c.src_out)
                c.dissolve = min(c.dissolve, c.frames)
                changed = True
    return changed


def fit(p: Project, mid: str) -> None:
    """Clips of a compound clip that got shorter end at its new end, here, in other compound clips and in the
    timelines waiting in the stack."""
    n = p.media[mid].frames
    _fit_tracks(p.tracks, mid, n)
    for holder in list(p.compounds.values()) + p.stack:
        tracks = [track_from(t) for t in holder["tracks"]]
        if _fit_tracks(tracks, mid, n):
            holder["tracks"] = [track_dict(t) for t in tracks]


def outermost(p: Project) -> Project:
    """A copy of the project with every open compound clip closed (DELIVER renders the whole timeline)."""
    q = Project.from_dict(p.to_dict())
    while q.stack:
        close(q)
    return q
