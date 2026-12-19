"""Resolve's Fast Review (the CUT page): a clip played through faster the longer it is, so a long take is looked over
in a few seconds and a short one is seen at about its own pace. No Qt, no MLT."""
from __future__ import annotations

REVIEW_SECONDS = 10.0          # how long a review of a long clip takes at most
MAX_SPEED = 32.0               # never faster than this (the player keeps up by dropping frames)


def speed(frames: int, fps: float) -> float:
    """The speed a review of `frames` plays at: 1 for anything up to REVIEW_SECONDS, then as fast as needed to get
    through it in REVIEW_SECONDS, at most MAX_SPEED."""
    if frames <= 0 or fps <= 0:
        return 1.0
    seconds = frames / fps
    return round(min(MAX_SPEED, max(1.0, seconds / REVIEW_SECONDS)), 3)


def span(length: int, marks, position: int) -> tuple[int, int] | None:
    """What a review plays: In to Out when both are set (or from In / up to Out), else the whole thing from the
    start. None when there's nothing to play."""
    if length <= 0:
        return None
    a, b = (list(marks) + [None, None])[:2]
    first = 0 if a is None else max(0, min(int(a), length - 1))
    last = length - 1 if b is None else max(0, min(int(b), length - 1))
    if last <= first:
        return None
    return first, last
