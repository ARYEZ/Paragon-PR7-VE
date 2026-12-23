"""Resolve 20's Music Editor (no Qt, no MLT): shorten a music clip to a length by taking out a stretch between beats,
with a short cross fade where the two parts meet, so the music keeps its start and its ending and the cut falls on the
beat.

`best_cut` chooses the stretch: exactly `length - target` frames go, starting on a beat, and ending as close to a beat
as possible (the bar carries on there); ties go to the cut nearest the clip's middle, away from its intro and ending
(the first and last KEEP of the clip are never cut). `apply` blades the clip (and its linked clips) at both ends, takes
the middle out with a ripple on those tracks and puts an audio cross fade on the joint."""
from __future__ import annotations

from .project import EditError, Project

KEEP = 0.1             # this share at either end is never cut (the intro and the ending)
FADE_SECONDS = 0.25    # the cross fade on the joint


def best_cut(beats: list[int], length: int, target: int) -> tuple[int, int]:
    """(first frame taken out, how many) in clip frames. `beats` are clip-relative beat frames."""
    remove = length - target
    if target < 1:
        raise EditError("The music can't be shortened to nothing.")
    if remove <= 0:
        raise EditError("The music is already that length or shorter.")
    keep = int(length * KEEP)
    beats = sorted(b for b in set(beats) if 0 <= b < length)
    if len(beats) < 2:
        raise EditError("Too few beats were found in the music to cut it on the beat.")
    best = None
    for a in beats:
        b = a + remove
        if a < keep or b > length - keep:
            continue
        off = min(abs(b - x) for x in beats)
        score = (off, abs((a + b) / 2 - length / 2))
        if best is None or score < best[0]:
            best = (score, a)
    if best is None:
        raise EditError("The music is too short to take that much out between its intro and its ending.")
    return best[1], remove


def apply(p: Project, clip_id: str, first: int, remove: int, fade: int) -> str:
    """Take clip frames first..first + remove - 1 out of the clip (and its linked clips), closing the gap on their
    tracks, with a `fade`-frame audio cross fade on the joint. Returns the id of the clip after the joint."""
    t, c = p.find(clip_id)
    group = p.linked([clip_id])
    tracks = {p.find(i)[0].id for i in group}
    a, b = c.start + first, c.start + first + remove
    p.blade(a, tracks)
    p.blade(b, tracks)
    middle = [x.id for tr in p.tracks if tr.id in tracks for x in tr.clips if x.start == a]
    if not middle:
        raise EditError("The music clip couldn't be cut there.")
    p.delete(middle, ripple=True)
    after = next(x for x in t.clips if x.start == a)
    if fade > 0:
        for i in [x.id for tr in p.tracks if tr.id in tracks and tr.kind == "audio" for x in tr.clips if x.start == a]:
            p.set_transition(i, fade, kind="+3")
    return after.id
