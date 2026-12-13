"""Output blanking (Resolve's Timeline > Output Blanking), no Qt, no MLT.

A timeline can carry a picture shape (an aspect ratio such as 2.35 : 1). Black bars then cover what lies outside it,
over every track, every grade and the captions: letterbox bars at the top and bottom for a wider shape, pillar bars
at the sides for a narrower one. Each timeline keeps its own (`project.blanking`, stored with the other timelines in
compounds[mid]["blanking"]); None = off."""
from __future__ import annotations

from . import nodes

# Resolve's list, widest last
RATIOS = (1.33, 1.66, 1.77, 1.85, 2.0, 2.35, 2.39, 2.4)


def name(ratio: float | None) -> str:
    return "OFF" if not ratio else f"{ratio:.2f}"


def bars(ratio: float | None, width: int, height: int) -> tuple[float, float, float, float]:
    """The bars as fractions of the frame: (left, right, top, bottom); all 0 when the shape is the frame's own."""
    if not ratio or ratio <= 0:
        return (0.0, 0.0, 0.0, 0.0)
    frame = width / height
    if abs(ratio - frame) < 0.01:                      # "1.77" is 16 : 9 (1.778): no bars
        return (0.0, 0.0, 0.0, 0.0)
    if ratio > frame:                                  # wider: letterbox (whole pixels, the same at top and bottom)
        kept = round(width / ratio / 2) * 2
        bar = (height - kept) / 2 / height
        return (0.0, 0.0, bar, bar)
    kept = round(height * ratio / 2) * 2               # narrower: pillar bars
    bar = (width - kept) / 2 / width
    return (bar, bar, 0.0, 0.0)


def window(ratio: float | None, width: int, height: int) -> dict | None:
    """The bars as a hard-edged window for build.py's mask (the kept picture, inverted: black goes outside it), or
    None when there are no bars."""
    fl, fr, ft, fb = bars(ratio, width, height)
    if not any((fl, fr, ft, fb)):
        return None
    w = nodes.crop_window(fl, fr, ft, fb)
    w["invert"] = True
    return w


def normal(value) -> float | None:
    """A stored value as a ratio, or None (off / unreadable)."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if 0.5 <= v <= 4.0 else None
