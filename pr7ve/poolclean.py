"""Removing media from the pool (Resolve's Media Pool "Remove Clips" and "Remove Unused Clips"), no Qt, no MLT.

The files on disk are never touched: only the project forgets them. A media the timelines use takes its clips with it
(everywhere: the open timeline, the others, compound insides, the stack), so nothing is left pointing at a media the
project no longer has. A file's subclips go with it (they are parts of that file). Timelines are removed with Delete
Timeline (timelines.py), not here."""

from __future__ import annotations

from .project import EditError, Project
from .smartbins import used

REMOVABLE = ("file", "compound", "multicam", "subclip")


def _with_parts(p: Project, ids) -> set[str]:
    """The media and the subclips of any file among them."""
    out = set(ids)
    out |= {m.id for m in p.media.values() if m.kind == "subclip" and m.parent in out}
    return out


def check(p: Project, ids) -> set[str]:
    ids = list(ids)
    if not ids:
        raise EditError("Choose the clips to remove in the media pool first.")
    for i in ids:
        m = p.media.get(i)
        if m is None:
            raise EditError("That clip isn't in this project's media pool.")
        if m.kind == "timeline":
            raise EditError(f"{m.name} is a timeline: remove it with File > Delete Timeline.")
        if m.kind not in REMOVABLE:
            raise EditError(f"{m.name} can't be removed.")
    return _with_parts(p, ids)


def clips_using(p: Project, ids) -> int:
    """How many timeline clips use these media (everywhere a clip can be)."""
    ids = set(ids)
    n = sum(1 for t in p.tracks for c in t.clips if c.media in ids)
    for d in list(p.compounds.values()) + p.stack:
        for t in d["tracks"]:
            n += sum(1 for c in t["clips"] if c["media"] in ids)
    return n


def usage(p: Project) -> dict:
    """Resolve's Usage column: how many timeline clips use each media (open timeline, other timelines and compound
    insides, the compound clips open above this one)."""
    out: dict = {}
    for t in p.tracks:
        for c in t.clips:
            out[c.media] = out.get(c.media, 0) + 1
    for d in list(p.compounds.values()) + p.stack:
        for t in d["tracks"]:
            for c in t["clips"]:
                out[c["media"]] = out.get(c["media"], 0) + 1
    return out


def remove(p: Project, ids) -> tuple[int, int]:
    """Remove the media (and their subclips, compound insides) and every clip using them: (media, clips) removed."""
    ids = check(p, ids)
    clips = clips_using(p, ids)
    for t in p.tracks:
        t.clips = [c for c in t.clips if c.media not in ids]
    for d in list(p.compounds.values()) + p.stack:
        for t in d["tracks"]:
            t["clips"] = [c for c in t["clips"] if c["media"] not in ids]
    # a link left with one clip is no link (as edits.delete_tracks does)
    count: dict = {}
    for t in p.tracks:
        for c in t.clips:
            if c.link:
                count[c.link] = count.get(c.link, 0) + 1
    for t in p.tracks:
        for c in t.clips:
            if c.link and count[c.link] < 2:
                c.link = None
    for i in ids:
        p.media.pop(i, None)
        p.compounds.pop(i, None)
        p.transcripts.pop(i, None)
    return len(ids), clips


def unused(p: Project) -> list[str]:
    """Pool media no timeline uses (a file stays while one of its subclips does), in pool order."""
    in_use = used(p)
    kept_parents = {m.parent for m in p.media.values() if m.kind == "subclip" and m.id in in_use}
    return [m.id for m in p.pool_items() if m.kind in REMOVABLE and m.id not in in_use and m.id not in kept_parents]
