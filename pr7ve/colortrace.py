"""Resolve's ColorTrace (COLOR page, right-click > ColorTrace / Timeline > ColorTrace): the grades of another
timeline copied onto the same shots in the open one, no Qt, no MLT.

A shot here is matched with a clip of the other timeline that shows the same media over the most of the same source
frames (a re-cut keeps its grades even when clips moved, were trimmed or were split). Clips with no such partner keep
their grade and are named, as Resolve lists them as unmatched."""
from __future__ import annotations

from . import remotegrade, timelinecompare, timelines
from .project import EditError, Project


def _video_dicts(tracks: list[dict]) -> list[dict]:
    return [c for t in tracks if t.get("kind") == "video" for c in t.get("clips", ())]


def _overlap(a_in: int, a_out: int, b_in: int, b_out: int) -> int:
    return max(0, min(a_out, b_out) - max(a_in, b_in) + 1)


def pairs(p: Project, source: str) -> tuple[list[tuple], list]:
    """([(clip here, the other timeline's clip as remotegrade._Stored)], [clips here with no partner])."""
    if source == p.timeline:
        raise EditError("Choose another timeline to trace grades from: this one is open.")
    others = [remotegrade._Stored(d) for d in _video_dicts(timelinecompare.tracks_of(p, source))]
    found, missing = [], []
    for t in p.tracks:
        if t.kind != "video":
            continue
        for c in t.clips:
            m = p.media.get(c.media)
            if m is None or m.kind not in ("file", "subclip"):
                continue
            best, score = None, 0
            for o in others:
                if o.media != c.media:
                    continue
                n = _overlap(c.src_in, c.src_out, int(o.d.get("src_in", 0)), int(o.d.get("src_out", -1)))
                if n > score or (n == score and n and best is not None and
                                 abs(o.d.get("start", 0) - c.start) < abs(best.d.get("start", 0) - c.start)):
                    best, score = o, n
            (found.append((c, best)) if best is not None else missing.append(c))
    return found, missing


def trace(p: Project, source: str) -> tuple[int, list[str]]:
    """Copy the grades; returns (clips whose grade changed, names of clips with no partner). EditError when no shot
    matched at all."""
    timelines._check(p, source)
    found, missing = pairs(p, source)
    if not found:
        raise EditError(f"No clip here shows the same shots as {p.media[source].name}.")
    changed = sum(1 for c, o in found if remotegrade._copy(o, c))
    return changed, [p.media[c.media].name for c in missing]
