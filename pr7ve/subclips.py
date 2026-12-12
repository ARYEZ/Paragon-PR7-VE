"""Resolve's subclips (no Qt, no MLT): a part of a media file kept in the media pool as an item of its own.

A subclip is a `Media` of kind "subclip": `parent` = the file's media id, `sub_in` = its first frame there, `frames` its
length; path, size, picture / sound are the parent's. It never goes on a timeline itself: every way into the timeline
(`resolve`) turns it into its parent with the source range (In, Out) = the subclip's frames, so a clip made from it is
a plain clip of the file and every edit, render and export works unchanged. In the source viewer it opens as the
parent with its In / Out marks set (Resolve shows the subclip's range there too).
"""
from __future__ import annotations

from .project import EditError, Media, Project

KIND = "subclip"


def is_subclip(m) -> bool:
    return m is not None and m.kind == KIND


def name_for(p: Project, parent: Media) -> str:
    """"<name>.sub", then ".sub2" ... (Resolve's naming), unique in the pool."""
    taken = {m.name for m in p.media.values()}
    base, n = f"{parent.name}.sub", 2
    name = base
    while name in taken:
        name, n = f"{base}{n}", n + 1
    return name


def make(p: Project, parent_id: str, first: int, last: int, name: str | None = None, bin: str | None = None) -> Media:
    """A subclip of file media `parent_id`, frames first..last."""
    m = p.media.get(parent_id)
    if m is None or m.kind != "file":
        raise EditError("Subclips are made from media files.")
    if m.still:
        raise EditError("A still picture has no frames to make a subclip of.")
    first, last = int(first), int(last)
    if not 0 <= first <= last <= m.frames - 1:
        raise EditError(f"Choose an In and Out inside {m.name} (0 to {m.frames - 1}).")
    s = Media(p.new_id("m"), m.path, name or name_for(p, m), last - first + 1, m.width, m.height, m.video, m.audio,
              False, bin or m.bin, KIND, "", parent_id, first)
    p.media[s.id] = s
    return s


def resolve(p: Project, media_id: str, source=(None, None)):
    """(media id to place, source (In, Out)) for anything from the pool: a subclip becomes its parent with its range
    (marks given inside the subclip count from its first frame and stay inside it); anything else is as it was."""
    m = p.media.get(media_id)
    if not is_subclip(m):
        return media_id, tuple(source)
    lo, hi = m.sub_in, m.sub_in + m.frames - 1
    a, b = source
    a = lo if a is None else max(lo, min(hi, lo + a))
    b = hi if b is None else max(a, min(hi, lo + b))
    return m.parent, (a, b)


def orphans(p: Project) -> list[str]:
    """Subclips whose parent isn't in the project any more."""
    return [m.id for m in p.media.values() if is_subclip(m) and m.parent not in p.media]
