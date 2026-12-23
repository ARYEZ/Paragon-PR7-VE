"""A timeline's Starting Timecode (Resolve's Timeline Settings: 01:00:00:00 there by default), no Qt, no MLT.

`project.start_tc` = frames added to every timeline position shown as a timecode (the viewer, the ruler, marks, the
Edit Index, markers, data burn-in). Positions inside PR7-VE stay counted from 0; only what is shown and typed moves.
Durations never move. Each timeline keeps its own (timelines.py stores it with the rest of the timeline)."""
from __future__ import annotations

from . import dropframe
from .project import EditError, Project

LONGEST_HOURS = 23                     # 23:59:59:ff is the last timecode there is


def frames_of(text: str, rate: float) -> int:
    """HH:MM:SS:FF (fewer fields count from the right; ; and . work as :) -> frames; EditError when unreadable."""
    r = max(1, round(rate))
    parts = text.strip().replace(";", ":").replace(".", ":").split(":")
    if not text.strip() or len(parts) > 4 or not all(x.strip().isdigit() for x in parts):
        raise EditError("Type a timecode such as 01:00:00:00.")
    h, m, s, f = ([0] * (4 - len(parts)) + [int(x) for x in parts])
    if m > 59 or s > 59 or f >= r or h > LONGEST_HOURS:
        raise EditError(f"That isn't a timecode at {r} frames a second: minutes and seconds go up to 59, frames "
                        f"up to {r - 1}, hours up to {LONGEST_HOURS}.")
    if dropframe.active(rate):
        try:
            return dropframe.frames_of(h, m, s, f, rate)
        except ValueError as e:
            raise EditError(str(e)) from None
    return ((h * 60 + m) * 60 + s) * r + f


def text(frames: int, rate: float) -> str:
    if dropframe.active(rate):
        return dropframe.text(frames, rate)
    r = max(1, round(rate))
    s, f = divmod(max(0, int(frames)), r)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def at(p: Project, frame: int) -> str:
    """The timecode shown for a timeline position."""
    return text(frame + p.start_tc, p.rate)


def set_start(p: Project, value: str) -> None:
    p.start_tc = frames_of(value, p.rate)
