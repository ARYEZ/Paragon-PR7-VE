"""The CUT page's Source Tape (Resolve's), no Qt, no MLT: every file in the media pool's bin laid end to end as one
long tape in the source viewer, so the whole shoot can be scrubbed through without opening clips one at a time. Marks
and the playhead are tape frames; `pick` turns them back into one file and its own In / Out, which is all the edit
keys ever see."""
from __future__ import annotations

import copy

from . import edits
from .project import EditError, Project

TAPE = "tape"                      # the source viewer's "media" while the tape shows


def files(media) -> list:
    """The files a tape can hold, in the order given (the pool's): kind "file" only (compound clips, timelines, titles
    and subclips are not footage on a card)."""
    return [m for m in media if getattr(m, "kind", "") == "file"]


def length_of(m, rate: float) -> int:
    return int(round(edits.STILL_SECONDS * rate)) if m.still else max(1, int(m.frames))


def layout(media, rate: float) -> list[tuple[str, int, int]]:
    """(media id, first tape frame, frames) per file, back to back."""
    out, at = [], 0
    for m in files(media):
        n = length_of(m, rate)
        out.append((m.id, at, n))
        at += n
    return out


def project(p: Project, media) -> tuple[Project, list]:
    """A Project holding the tape (each file on v1 / a1 at its place, picture and sound linked) and its layout."""
    tape = Project(p.width, p.height, p.fps)
    lay = layout(media, p.rate)
    if not lay:
        raise EditError("The media pool has no clips for the source tape.")
    by_id = {m.id: m for m in media}
    for mid, start, n in lay:
        m = by_id[mid]
        tape.media[mid] = copy.copy(m)
        tape.place(mid, "v1" if m.video else None, "a1" if m.audio else None, start, 0, n - 1)
    return tape, lay


def at(lay, frame: int) -> tuple[str, int, int] | None:
    """(media id, the file's frame, index) at a tape frame; None past the end."""
    for i, (mid, start, n) in enumerate(lay):
        if start <= frame < start + n:
            return mid, frame - start, i
    return None


def pick(lay, marks, position: int) -> tuple[str, tuple] | None:
    """What an edit takes from the tape: the file under the In mark (else under the playhead) and its own In / Out
    (Out held inside that file; a mark on another file is dropped: one clip per edit, as Resolve's tape)."""
    a, b = marks
    hit = at(lay, a if a is not None else b if b is not None else position)
    if hit is None:
        return None
    mid, _, i = hit
    start, n = lay[i][1], lay[i][2]
    inside = lambda f: f is not None and start <= f < start + n          # noqa: E731
    return mid, (a - start if inside(a) else None, b - start if inside(b) else None)


def tape_frame(lay, media_id: str, frame: int) -> int | None:
    """A file's frame on the tape (the first copy); None when the file isn't on it."""
    for mid, start, n in lay:
        if mid == media_id and 0 <= frame < n:
            return start + frame
    return None
