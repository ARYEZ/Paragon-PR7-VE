"""The COLOR page's clip filter (Resolve's thumbnail timeline filter): which timeline clips the clip strip and the
Lightbox show. No Qt, no MLT."""
from __future__ import annotations

from . import clipmarkers, flags, nodes

FILTERS = {"all": "All Clips", "track": "Current Track", "graded": "Graded Clips", "ungraded": "Ungraded Clips",
           "flagged": "Flagged Clips", "marked": "Clips with Markers"}


def keep(clip, mode: str, track_id: str | None = None, clip_track: str | None = None) -> bool:
    """Whether `clip` (on track `clip_track`) shows under `mode`; "track" keeps the current clip's track
    (`track_id`; None = every track)."""
    if mode == "graded":
        return not nodes.neutral(clip)
    if mode == "ungraded":
        return nodes.neutral(clip)
    if mode == "flagged":
        return bool(flags.of(clip))
    if mode == "marked":
        return bool(clipmarkers.shown(clip))
    if mode == "track":
        return track_id is None or clip_track == track_id
    return True


def shown(p, clips, mode: str, current=None) -> list:
    """The clips (in the order given) the filter keeps. The current clip always stays, so the controls never act
    on a clip the strip doesn't show."""
    if mode not in FILTERS or mode == "all":
        return list(clips)
    where = {c.id: t.id for t in p.tracks if t.kind == "video" for c in t.clips}
    track_id = where.get(current.id) if current is not None else None
    return [c for c in clips if (current is not None and c.id == current.id)
            or keep(c, mode, track_id, where.get(c.id))]
