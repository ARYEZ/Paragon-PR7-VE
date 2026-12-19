"""Source clip markers (Resolve's): M while the source viewer shows a media pool file marks the file itself
(`Media.markers` = [{frame (a frame of the file), name, note, color, frames}]). A clip edited into a timeline from it
afterwards carries copies of the markers inside its range as clip markers (clipmarkers.py, the same source frames),
so they show on the timeline and move with the clip. No Qt, no MLT."""
from __future__ import annotations

from . import markers
from .project import EditError, Project


def of(m) -> list[dict]:
    """The file's markers, full marker dicts plus their "frame", in frame order."""
    out = []
    for v in getattr(m, "markers", None) or ():
        d = markers.normal(v)
        d["frame"] = int(v.get("frame", 0))
        out.append(d)
    return sorted(out, key=lambda d: d["frame"])


def at(m, frame: int) -> dict | None:
    return next((d for d in of(m) if d["frame"] == frame), None)


def _store(m, items: list[dict]):
    m.markers = [{"frame": d["frame"], "name": d["name"], "note": d["note"], "color": d["color"],
                  "frames": d["frames"]} for d in sorted(items, key=lambda d: d["frame"])]


def _media(p: Project, media_id: str):
    m = p.media.get(media_id)
    if m is None or m.kind != "file":
        raise EditError("Only a file in the media pool can be marked in the source viewer.")
    return m


def add(p: Project, media_id: str, frame: int, color: str = markers.DEFAULT_COLOR, name: str = "") -> dict:
    m = _media(p, media_id)
    if not m.still and not 0 <= frame < m.frames:
        raise EditError("That frame isn't in the clip.")
    if at(m, frame) is not None:
        raise EditError("There's a marker there already.")
    d = markers.normal({"name": name, "color": color})
    d["frame"] = frame
    _store(m, of(m) + [d])
    return d


def update(p: Project, media_id: str, frame: int, **values):
    m = _media(p, media_id)
    items = of(m)
    for d in items:
        if d["frame"] == frame:
            d.update(markers.normal({**d, **values}))
            break
    else:
        raise EditError("There's no marker there.")
    _store(m, items)


def delete(p: Project, media_id: str, frame: int | None = None):
    m = _media(p, media_id)
    _store(m, [] if frame is None else [d for d in of(m) if d["frame"] != frame])


def for_clip(m, src_in: int, src_out: int) -> list[dict]:
    """The clip markers a new timeline clip of this file over src_in..src_out starts with."""
    return [{"frame": d["frame"], "name": d["name"], "note": d["note"], "color": d["color"], "frames": d["frames"]}
            for d in of(m) if src_in <= d["frame"] <= src_out]
