"""Resolve's Edit Index (no Qt, no MLT): every edit on the open timeline, or every marker, as rows for the EDIT page's
INDEX panel. Edits are listed in record order (start, then track from the top: subtitle, video, audio), numbered as
Resolve numbers events; a search keeps the rows where every word is found in the row's text."""
from __future__ import annotations

from dataclasses import dataclass

from . import markers as markers_mod
from .project import TITLE_NAMES

EDIT_COLUMNS = ("#", "NAME", "TRACK", "REC IN", "REC OUT", "SRC IN", "SRC OUT", "DUR")
MARKER_COLUMNS = ("#", "NAME", "COLOR", "START", "DUR", "NOTES")


@dataclass
class Row:
    cells: tuple            # what the table shows, in the mode's columns
    frame: int              # where the playhead goes
    clip: str | None = None  # the edit's clip id (None for markers)
    track: str | None = None
    off: bool = False       # a switched-off clip (dimmed)
    color: str = ""         # the clip's colour or the marker's

    def text(self) -> str:
        return " ".join(str(c) for c in self.cells).casefold()


def clip_name(project, clip) -> str:
    """The name the index shows: the file's name, a title's kind, or a caption's words."""
    if project.is_title(clip):
        if project.is_adjustment(clip):
            return "Adjustment Clip"
        return TITLE_NAMES.get(str(clip.get("kind")), "Title")
    m = project.media.get(clip.media)
    if m is not None and m.kind == "subtitle":
        return " ".join(str(clip.get("text") or "").split())
    return m.name if m is not None else clip.media


def _order(project):
    kinds = {"subtitle": 0, "video": 1, "audio": 2}
    tracks = list(project.tracks)
    video = [t for t in tracks if t.kind == "video"]
    rank = {}
    for t in tracks:
        if t.kind == "video":                        # V2 above V1, as the timeline shows them
            rank[t.id] = (kinds["video"], len(video) - video.index(t))
        else:
            rank[t.id] = (kinds.get(t.kind, 3), tracks.index(t))
    return rank


def edits(project, timecode) -> list[Row]:
    rank = _order(project)
    found = []
    for t in project.tracks:
        for c in t.clips:
            found.append((c.start, rank[t.id], t, c))
    found.sort(key=lambda x: (x[0], x[1]))
    rate = project.rate
    rows = []
    for n, (_s, _r, t, c) in enumerate(found, 1):
        rows.append(Row((n, clip_name(project, c), t.name, timecode(c.start, rate), timecode(c.end, rate),
                         timecode(c.src_in, rate), timecode(c.src_out + 1, rate), timecode(c.end - c.start, rate)),
                        c.start, c.id, t.id, bool(c.get("disabled")), str(c.get("clip_color") or "")))
    return rows


def marker_rows(project, timecode) -> list[Row]:
    rate = project.rate
    rows = []
    for n, f in enumerate(sorted(project.markers), 1):
        m = markers_mod.normal(project.markers[f])
        rows.append(Row((n, m["name"], m["color"].upper(), timecode(f, rate), timecode(m["frames"], rate), m["note"]),
                        f, color=m["color"]))
    return rows


def rows(project, mode: str, timecode, search: str = "") -> list[Row]:
    found = edits(project, timecode) if mode == "edits" else marker_rows(project, timecode)
    words = search.casefold().split()
    if words:
        found = [r for r in found if all(w in r.text() for w in words)]
    return found
