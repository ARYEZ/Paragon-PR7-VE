"""Clip markers (Resolve's): M with clips chosen under the playhead marks the clips, not the timeline. A clip marker is
kept at a frame of the clip's own source (`props["markers"]` = [{frame, name, note, color, frames}]), so moving,
trimming, bladeing, copying and Undo carry it with the clip without any code of their own; a part trimmed away just
isn't shown. No Qt, no MLT."""
from __future__ import annotations

from . import markers
from .project import EditError, Project


def of(clip) -> list[dict]:
    """The clip's markers, each a full marker dict plus its source "frame", in frame order."""
    out = []
    for v in clip.props.get("markers") or ():
        m = markers.normal(v)
        m["frame"] = int(v.get("frame", 0))
        out.append(m)
    return sorted(out, key=lambda m: m["frame"])


def shown(clip) -> list[tuple[int, dict]]:
    """(timeline frame, marker) for the markers inside the part of the source the clip shows."""
    return [(clip.start + m["frame"] - clip.src_in, m) for m in of(clip) if clip.src_in <= m["frame"] <= clip.src_out]


def source_frame(clip, at: int) -> int:
    return clip.src_in + at - clip.start


def at(clip, frame: int) -> dict | None:
    """The marker shown at timeline `frame` on this clip."""
    return next((m for f, m in shown(clip) if f == frame), None)


def _store(clip, items: list[dict]):
    keep = [{"frame": m["frame"], "name": m["name"], "note": m["note"], "color": m["color"], "frames": m["frames"]}
            for m in sorted(items, key=lambda m: m["frame"])]
    if keep:
        clip.props["markers"] = keep
    else:
        clip.props.pop("markers", None)


def _clip(p: Project, clip_id: str):
    found = p.find(clip_id)
    if found is None:
        raise EditError("That clip is no longer on the timeline.")
    return found[1]


def add(p: Project, clip_ids, frame: int, color: str = markers.DEFAULT_COLOR, name: str = "") -> list[str]:
    """A marker at timeline `frame` on every given clip under it (those already marked there are left as they are);
    the ids marked. EditError when none of them is under `frame`."""
    done = []
    for cid in clip_ids:
        c = _clip(p, cid)
        if not c.start <= frame < c.end:
            continue
        if at(c, frame) is None:
            m = markers.normal({"name": name, "color": color})
            m["frame"] = source_frame(c, frame)
            _store(c, of(c) + [m])
            done.append(cid)
    if not done and not any(_clip(p, i).start <= frame < _clip(p, i).end for i in clip_ids):
        raise EditError("Move the playhead onto the clip to mark it.")
    return done


def update(p: Project, clip_id: str, frame: int, **values):
    """Change the marker shown at timeline `frame` (name, note, color, frames)."""
    c = _clip(p, clip_id)
    items = of(c)
    src = source_frame(c, frame)
    for m in items:
        if m["frame"] == src:
            m.update(markers.normal({**m, **values}))
            break
    else:
        raise EditError("There's no clip marker there.")
    _store(c, items)


def delete(p: Project, clip_id: str, frame: int | None = None):
    """Remove the clip's marker shown at timeline `frame`, or all of them (None)."""
    c = _clip(p, clip_id)
    if frame is None:
        _store(c, [])
        return
    src = source_frame(c, frame)
    _store(c, [m for m in of(c) if m["frame"] != src])


def all_frames(p: Project) -> list[int]:
    """Every timeline frame a clip marker is shown at in the open timeline (for Shift+Up / Shift+Down)."""
    return sorted({f for t in p.tracks for c in t.clips for f, _m in shown(c)})
