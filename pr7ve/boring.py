"""Resolve's Boring Detector (the CUT page): picture clips that stay on screen too long ("boring") and ones too short
to read ("jump cuts"), marked on the timeline so a long edit can be tightened. No Qt."""
from __future__ import annotations

LONG_SECONDS = 10.0            # longer than this: boring
SHORT_SECONDS = 1.0            # shorter than this: a jump cut
LIMITS = (0.1, 3600.0)


def check(long_s, short_s) -> tuple[float, float]:
    """The two limits as numbers inside LIMITS; the short one below the long one (ValueError otherwise)."""
    long_s, short_s = float(long_s), float(short_s)
    for v in (long_s, short_s):
        if not LIMITS[0] <= v <= LIMITS[1]:
            raise ValueError(f"Give a number of seconds between {LIMITS[0]:g} and {LIMITS[1]:g}.")
    if short_s >= long_s:
        raise ValueError("A jump cut must be shorter than a boring clip.")
    return long_s, short_s


def find(p, long_s: float = LONG_SECONDS, short_s: float = SHORT_SECONDS) -> dict[str, str]:
    """{clip id: "boring" | "jump"} for the open timeline's switched-on clips on visible video tracks (adjustment
    clips aside): longer than `long_s` seconds, or shorter than `short_s`."""
    out = {}
    rate = p.rate
    for t in p.video_tracks():
        if t.hidden:
            continue
        for c in t.clips:
            if c.props.get("disabled") or p.is_adjustment(c):
                continue
            seconds = c.frames / rate
            if seconds > long_s:
                out[c.id] = "boring"
            elif seconds < short_s:
                out[c.id] = "jump"
    return out
