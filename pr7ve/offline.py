"""Resolve's offline reference clip (Timeline > Link Offline Reference Clip; the source viewer's Offline mode), no
Qt, no MLT: a finished movie (the offline edit, a client's cut) linked to a timeline and shown frame for frame beside
it, so a conform can be checked shot by shot.

`project.offline_refs` = {timeline media id: {"media": id, "offset": frames}}: the reference's frame shown at
timeline frame f is offset + f (offset < 0 when the reference starts later, e.g. after a slate)."""
from __future__ import annotations

from . import timelines
from .project import EditError, Project


def of(p: Project) -> dict | None:
    """The open timeline's reference, None when none is linked (or its media is gone)."""
    ref = (getattr(p, "offline_refs", None) or {}).get(p.timeline)
    if not ref or ref.get("media") not in p.media:
        return None
    return ref


def link(p: Project, media_id: str, offset: int = 0) -> None:
    timelines.ensure(p)
    m = p.media.get(media_id)
    if m is None or m.kind not in ("file", "subclip") or not m.video or m.still:
        raise EditError("An offline reference is a video file in the media pool.")
    p.offline_refs[p.timeline] = {"media": media_id, "offset": int(offset)}


def unlink(p: Project) -> bool:
    return p.offline_refs.pop(p.timeline, None) is not None


def frame_for(p: Project, frame: int) -> int | None:
    """The reference's own frame at timeline frame `frame`, None when it has none there (before it / past it)."""
    ref = of(p)
    if ref is None:
        return None
    m = p.media[ref["media"]]
    at = int(ref["offset"]) + int(frame) + (m.sub_in if m.kind == "subclip" else 0)
    first = m.sub_in if m.kind == "subclip" else 0
    return at if first <= at < first + m.frames else None

