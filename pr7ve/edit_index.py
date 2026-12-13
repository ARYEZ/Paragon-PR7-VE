"""Resolve's Edit Index (no Qt, no MLT): every edit on the open timeline, or every marker, as rows for the EDIT page's
INDEX panel. Edits are listed in record order (start, then track from the top: subtitle, video, audio), numbered as
Resolve numbers events; a search keeps the rows where every word is found in the row's text."""
from __future__ import annotations

from dataclasses import dataclass

from . import flags, markers as markers_mod
from .project import TITLE_NAMES

EDIT_COLUMNS = ("#", "NAME", "TRACK", "REC IN", "REC OUT", "SRC IN", "SRC OUT", "DUR", "CLIP COLOR", "FLAGS")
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
    rate, st = project.rate, project.start_tc
    rows = []
    for n, (_s, _r, t, c) in enumerate(found, 1):
        rows.append(Row((n, clip_name(project, c), t.name, timecode(c.start + st, rate), timecode(c.end + st, rate),
                         timecode(c.src_in, rate), timecode(c.src_out + 1, rate), timecode(c.end - c.start, rate),
                         str(c.get("clip_color") or "").upper(), " ".join(flags.of(c)).upper()),
                        c.start, c.id, t.id, bool(c.get("disabled")), str(c.get("clip_color") or "")))
    return rows


def marker_rows(project, timecode) -> list[Row]:
    """Timeline markers and clip markers (Resolve lists both), in time order; a clip marker's row carries its clip
    (choosing the row chooses it) and its name says which clip. A marker shared by linked clips (M marks the picture
    and its sound alike) is one row."""
    from . import clipmarkers
    rate = project.rate
    found = [(f, 0, markers_mod.normal(project.markers[f]), None, None) for f in project.markers]
    seen = set()
    for t in project.tracks:
        for c in t.clips:
            for f, m in clipmarkers.shown(c):
                key = (f, c.link or c.id, m["name"], m["color"], m["note"])
                if key in seen:
                    continue
                seen.add(key)
                found.append((f, 1, m, c, t.id))
    found.sort(key=lambda x: (x[0], x[1]))
    rows = []
    for n, (f, _kind, m, c, tid) in enumerate(found, 1):
        name = m["name"] if c is None else f"{m['name'] or 'Clip marker'} · {clip_name(project, c)}"
        rows.append(Row((n, name, m["color"].upper(), timecode(f + project.start_tc, rate), timecode(m["frames"], rate),
                         m["note"]),
                        f, clip=None if c is None else c.id, track=tid, color=m["color"]))
    return rows


def rows(project, mode: str, timecode, search: str = "") -> list[Row]:
    found = edits(project, timecode) if mode == "edits" else marker_rows(project, timecode)
    words = search.casefold().split()
    if words:
        found = [r for r in found if all(w in r.text() for w in words)]
    return found
