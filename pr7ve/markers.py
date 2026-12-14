"""Timeline markers (Resolve's), no Qt, no MLT.

`Project.markers` = {frame: {"name", "note", "color", "frames"}}: a name and notes, a colour (Resolve's sixteen are
blues, greens and yellows: the family's own here, `COLORS`) and a duration in frames (1 = a point, more = a stretch the
ruler shows as a bar). Old projects kept a plain name string per frame: `normal` reads either.

YouTube chapters (Resolve's DELIVER "Chapters from markers"): `chapters` turns the markers into "0:00 Intro" lines for
a video's description. YouTube shows chapters only when the first starts at 0:00, there are at least three and each
is at least ten seconds long: the first is added when no marker sits on frame 0, and `chapter_problems` says what
would stop YouTube showing them. `index_csv` is the Edit Index's marker list as CSV.
"""
from __future__ import annotations

import csv
import io

from .project import EditError

# the family's colours (hues 318 -> 0 -> 42 degrees, pearl and onyx), in the order the dialog shows them
COLORS = {"pink": "#F06292", "rose": "#F0507A", "red": "#F4353A", "orange": "#FF7A1A", "amber": "#F2A03D",
          "peach": "#F4B49A", "pearl": "#E8E2E4", "onyx": "#6E666C"}
DEFAULT_COLOR = "pink"
YOUTUBE_MIN_SECONDS = 10
YOUTUBE_MIN_CHAPTERS = 3


def normal(value) -> dict:
    """A marker as a dict with every field (a plain string from an older project is its name)."""
    if isinstance(value, str):
        value = {"name": value}
    value = dict(value or {})
    color = value.get("color", DEFAULT_COLOR)
    return {"name": str(value.get("name", "")), "note": str(value.get("note", "")),
            "color": color if color in COLORS else DEFAULT_COLOR, "frames": max(1, int(value.get("frames", 1)))}


def of(project, frame: int) -> dict | None:
    v = project.markers.get(frame)
    return None if v is None else normal(v)


def at_or_over(project, frame: int) -> int | None:
    """The marker whose stretch covers `frame` (a point marker only on its own frame), the latest starting one."""
    hits = [f for f, v in project.markers.items() if f <= frame < f + normal(v)["frames"]]
    return max(hits) if hits else None


def add(project, frame: int, **fields) -> dict:
    if frame < 0:
        raise EditError("a marker can't go before the start")
    m = normal({**normal(project.markers.get(frame, {})), **fields})
    project.markers[frame] = m
    return m


def update(project, frame: int, **fields) -> dict:
    if frame not in project.markers:
        raise EditError("there's no marker there")
    return add(project, frame, **fields)


def move(project, frame: int, to: int) -> int:
    if frame not in project.markers:
        raise EditError("there's no marker there")
    to = max(0, to)
    if to != frame and to in project.markers:
        raise EditError("there's a marker there already")
    project.markers[to] = normal(project.markers.pop(frame))
    return to


def note_ripple(project, at: int, shift: int, floor: int = 0) -> None:
    """Called by the ripple edits (insert's make_room, delete_range, ripple_trim): what at or after `at` moved
    `shift` frames, landing no earlier than `floor` (a removed stretch's start). Kept only while the window asks
    (`project.ripple_log` is a list during an edit)."""
    log = getattr(project, "ripple_log", None)
    if log is not None and shift:
        log.append((at, shift, floor))


def ripple(project, log) -> int:
    """Resolve's Ripple Timeline Markers: move the timeline markers at or after each ripple's point by its shift, in
    the order the edits happened. A marker in removed time goes to where the time was removed; one that would land
    on another marker stays where it was. Returns how many moved."""
    moved = 0
    for at, shift, floor in log:
        frames = sorted((f for f in project.markers if f >= at), reverse=shift > 0)
        for f in frames:
            to = max(floor, f + shift)
            if to == f or to in project.markers:
                continue
            project.markers[to] = normal(project.markers.pop(f))
            moved += 1
    return moved


def delete(project, frame: int) -> None:
    if project.markers.pop(frame, None) is None:
        raise EditError("there's no marker there")


def clear(project) -> int:
    n = len(project.markers)
    project.markers.clear()
    return n


def near(project, frame: int, direction: int) -> int | None:
    """The next (1) or previous (-1) marker from `frame`."""
    fs = sorted(project.markers)
    if direction > 0:
        return next((f for f in fs if f > frame), None)
    return next((f for f in reversed(fs) if f < frame), None)


# ---------------------------------------------------------------------- chapters and the index
def timestamp(seconds: float) -> str:
    """YouTube's form: 0:00, 12:34, 1:02:03."""
    s = int(seconds)
    h, m, s = s // 3600, s // 60 % 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def chapter_list(project, first: int = 0, end: int | None = None) -> list[tuple[int, str]]:
    """(frame, title) per chapter of the stretch [first, end) (the whole timeline by default), frames counted from
    `first`; an "Intro" at 0 when no marker is there; unnamed markers are "Chapter n"."""
    end = project.length if end is None else end
    out = []
    for n, f in enumerate(sorted(project.markers), 1):
        if not first <= f < max(first + 1, end):
            continue                                   # outside what's rendered
        out.append((f - first, normal(project.markers[f])["name"].strip() or f"Chapter {n}"))
    if not out or out[0][0] != 0:
        out.insert(0, (0, "Intro"))
    return out


def chapters(project, first: int = 0, end: int | None = None) -> str:
    return "\n".join(f"{timestamp(f / project.rate)} {t}" for f, t in chapter_list(project, first, end)) + "\n"


def chapter_problems(project, first: int = 0, end: int | None = None) -> list[str]:
    end = project.length if end is None else end
    cs = chapter_list(project, first, end)
    out = []
    if len(cs) < YOUTUBE_MIN_CHAPTERS:
        out.append(f"YouTube shows chapters only when there are at least {YOUTUBE_MIN_CHAPTERS}.")
    ends = [f for f, _t in cs[1:]] + [end - first]
    short = [t for (f, t), e in zip(cs, ends) if (e - f) / project.rate < YOUTUBE_MIN_SECONDS]
    if short:
        out.append(f"YouTube needs every chapter to be at least {YOUTUBE_MIN_SECONDS} seconds long: "
                   + ", ".join(short) + ".")
    return out


def index_csv(project, timecode) -> str:
    """The markers as Resolve's Edit Index lists them: #, Name, Color, Start, Duration, Notes (CRLF, for Excel)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["#", "Name", "Color", "Start", "Duration", "Notes"])
    for n, f in enumerate(sorted(project.markers), 1):
        m = normal(project.markers[f])
        w.writerow([n, m["name"], m["color"].title(), timecode(f + project.start_tc, project.rate), timecode(m["frames"], project.rate),
                    m["note"]])
    return buf.getvalue()
