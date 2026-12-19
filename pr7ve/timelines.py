"""Several timelines in one project (Resolve's), no Qt, no MLT.

A timeline is media of kind "timeline" (it shows in the media pool). The one being edited is the project's own
`tracks` / `markers` (`project.timeline` = its media id); every other one waits in `project.compounds[media_id]` as a
compound clip's inside does ({"tracks", "markers", "at"}: "at" = the playhead it had), so compound.py's code plays,
opens and decomposes a timeline edited into another one exactly as a compound clip.

- `new` (File > New Timeline), `from_clips` (the media pool's Create New Timeline Using Selected Clips), `switch` (a double-click on a timeline in the media pool), `duplicate`, `rename`,
  `delete` (refused for the last one and for one used in another timeline).
- Switching closes the compound clips open in the timeline left, stores it (its length becomes the media's; clips of
  it in other timelines that now run past its end are cut there: `compound.fit`) and loads the other.
"""
from __future__ import annotations

import copy
from dataclasses import replace

from . import compound
from .project import EditError, Media, Project, Track, track_dict, track_from

KIND = "timeline"
FIRST = "t1"


def ensure(p: Project) -> None:
    """A project always has a timeline (projects from before 0.14 get "Timeline 1" for theirs)."""
    if p.timeline in p.media and p.media[p.timeline].kind == KIND:
        return
    p.timeline = FIRST
    p.media[FIRST] = Media(FIRST, "", "Timeline 1", max(1, p.length), p.width, p.height, kind=KIND)


def all_of(p: Project) -> list[Media]:
    return [m for m in p.media.values() if m.kind == KIND]


def current(p: Project) -> Media:
    return p.media[p.timeline]


def _new_name(p: Project, base: str = "Timeline") -> str:
    names = {m.name for m in p.media.values()}
    n = 1
    while f"{base} {n}" in names:
        n += 1
    return f"{base} {n}"


def _outer(p: Project) -> tuple[list[dict], dict]:
    """The current timeline's tracks and markers as stored, wherever the editor is (inside compound clips too)."""
    if p.stack:
        return p.stack[0]["tracks"], p.stack[0]["markers"]
    return [track_dict(t) for t in p.tracks], {str(k): v for k, v in p.markers.items()}


def _leave(p: Project, at: int) -> None:
    """Store the current timeline (compound clips open in it are closed first)."""
    if p.stack:
        at = p.stack[0].get("at", at)
    while p.stack:
        compound.close(p)
    m = current(p)
    p.compounds[m.id] = {"tracks": [track_dict(t) for t in p.tracks],
                         "markers": {str(k): v for k, v in p.markers.items()}, "at": int(at),
                         "grade": copy.deepcopy(p.timeline_grade), "blanking": p.blanking,
                         "sizing": dict(p.output_sizing), "start_tc": p.start_tc}
    m.frames = max(1, p.length)
    m.video = True
    m.audio = any(t.kind == "audio" and t.clips for t in p.tracks)
    compound.fit(p, m.id)


def _enter(p: Project, mid: str) -> int:
    d = p.compounds.pop(mid)
    p.tracks = [track_from(t) for t in d["tracks"]]
    p.markers = {int(k): v for k, v in d.get("markers", {}).items()}
    p.timeline_grade = copy.deepcopy(d.get("grade", {}))
    p.blanking = d.get("blanking")
    p.output_sizing = dict(d.get("sizing", {}))
    p.start_tc = int(d.get("start_tc", 0))
    p.timeline = mid
    for kind in ("video", "audio"):
        if not any(t.kind == kind for t in p.tracks):
            p.add_track(kind)
    return int(d.get("at", 0))


def _check(p: Project, mid: str) -> Media:
    m = p.media.get(mid)
    if m is None or m.kind != KIND:
        raise EditError("that isn't a timeline")
    return m


def new(p: Project, name: str | None = None, at: int = 0) -> str:
    """A new empty timeline (V1, A1), opened; returns its media id. `at` = the playhead of the one left."""
    ensure(p)
    _leave(p, at)
    mid = p.new_id("t")
    p.media[mid] = Media(mid, "", (name or "").strip() or _new_name(p), 1, p.width, p.height, audio=False, kind=KIND)
    p.compounds[mid] = {"tracks": [track_dict(Track("v1", "video", "V1")), track_dict(Track("a1", "audio", "A1"))],
                        "markers": {}, "at": 0}
    _enter(p, mid)
    return mid


def from_clips(p: Project, items, name: str | None = None, at: int = 0) -> str:
    """Resolve's Create New Timeline Using Selected Clips: a new timeline (opened) holding `items` = [(media id,
    (In, Out) in its frames or (None, None))] end to end on V1 / A1, picture and sound linked; returns its id.
    Timelines aren't clips here (Resolve offers it for clips only); EditError when nothing is left."""
    from . import edits
    items = [(mid, rng) for mid, rng in items if p.media[mid].kind != KIND]
    if not items:
        raise EditError("Choose clips in the media pool first: a timeline is made from clips, not timelines.")
    for mid, _rng in items:
        if p.media[mid].kind in compound.NESTED:
            compound.check_placeable(p, mid)
    tid = new(p, name, at)
    end = 0
    for mid, rng in items:
        m = p.media[mid]
        _where, s_in, s_out = edits.source_range(p, mid, end, (None, None), rng or (None, None))
        made = p.place(mid, "v1" if m.video else None, "a1" if m.audio else None, end, s_in, s_out)
        end = max([c.end for c in made] + [end])
    return tid


def switch(p: Project, mid: str, at: int = 0) -> int:
    """Open another timeline; returns the playhead it had. The current one: only its compound clips close."""
    _check(p, mid)
    if mid == p.timeline:
        back = p.stack[0].get("at", at) if p.stack else at
        while p.stack:
            compound.close(p)
        return back
    _leave(p, at)
    return _enter(p, mid)


def duplicate(p: Project, mid: str, name: str | None = None) -> str:
    """A copy of a timeline under a new name ("Timeline 1 copy"), new clip ids; the editor stays where it is."""
    m = _check(p, mid)
    if mid == p.timeline:
        tracks, marks = _outer(p)
        frames = max(1, max((track_from(t).end for t in tracks), default=0))
        graded, blank, start = p.timeline_grade, p.blanking, p.start_tc
        sized = dict(p.output_sizing)
    else:
        tracks, marks, frames = p.compounds[mid]["tracks"], p.compounds[mid].get("markers", {}), m.frames
        graded, blank = p.compounds[mid].get("grade", {}), p.compounds[mid].get("blanking")
        start = p.compounds[mid].get("start_tc", 0)
        sized = dict(p.compounds[mid].get("sizing", {}))
    links: dict[str, str] = {}
    copied = []
    for t in tracks:
        t = track_from(t)
        clips = []
        for c in t.clips:
            link = links.setdefault(c.link, p.new_id("l")) if c.link else None
            clips.append(replace(c, id=p.new_id("c"), link=link, props=dict(c.props)))
        copied.append(track_dict(replace(t, clips=clips, props=dict(t.props))))
    new_id = p.new_id("t")
    base = (name or "").strip() or f"{m.name} copy"
    nm, n = base, 2
    while any(x.name == nm for x in p.media.values()):
        nm, n = f"{base} {n}", n + 1
    p.media[new_id] = replace(m, id=new_id, name=nm, frames=frames)
    p.compounds[new_id] = {"tracks": copied, "markers": dict(marks), "at": 0, "grade": copy.deepcopy(graded),
                           "blanking": blank, "sizing": sized, "start_tc": start}
    return new_id


def rename(p: Project, mid: str, name: str) -> None:
    m = _check(p, mid)
    name = (name or "").strip()
    if not name:
        raise EditError("a timeline needs a name")
    if any(x.name == name and x.id != mid for x in all_of(p)):
        raise EditError(f"there is a timeline called {name} already")
    m.name = name


def used_in(p: Project, mid: str) -> str | None:
    """The name of a timeline or compound clip that holds the timeline `mid`, None when none does."""
    if any(c.media == mid for t in p.tracks for c in t.clips) or \
            any(c["media"] == mid for s in p.stack for t in s["tracks"] for c in t["clips"]):
        return current(p).name
    for holder, d in p.compounds.items():
        if any(c["media"] == mid for t in d["tracks"] for c in t["clips"]):
            return p.media[holder].name if holder in p.media else holder
    return None


def delete(p: Project, mid: str, at: int = 0) -> int | None:
    """Delete a timeline (its clips' media stay in the pool). The open one: the next one opens; returns its
    playhead then, else None."""
    m = _check(p, mid)
    others = [x for x in all_of(p) if x.id != mid]
    if not others:
        raise EditError("a project keeps one timeline at least")
    holder = used_in(p, mid)
    if holder is not None:
        raise EditError(f"{m.name} is used in {holder}: delete it there first")
    back = None
    if mid == p.timeline:
        later = [x for x in all_of(p)]
        i = later.index(m)
        nxt = later[i + 1] if i + 1 < len(later) else later[i - 1]
        while p.stack:
            compound.close(p)
        back = _enter(p, nxt.id)
    p.compounds.pop(mid, None)
    del p.media[mid]
    return back


def sync(p: Project) -> None:
    """The open timeline's length in its media (the pool shows it), after an edit."""
    if p.timeline in p.media and not p.stack:
        p.media[p.timeline].frames = max(1, p.length)
