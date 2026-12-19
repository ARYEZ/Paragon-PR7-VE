"""The source viewer's waveform for a sound-only file (no Qt, no MLT), as Resolve shows one in the viewer: the
file's per-frame peaks (the media pool's analyser reads them) folded into one bar per column."""
from __future__ import annotations


def bars(peaks: list[float], columns: int) -> list[float]:
    """The loudest peak under each of `columns` columns (0..1); a column narrower than a frame shows its frame."""
    n = len(peaks)
    if n == 0 or columns <= 0:
        return []
    out = []
    for c in range(columns):
        a = c * n // columns
        b = max(a + 1, (c + 1) * n // columns)
        out.append(min(1.0, max(peaks[a:b])))
    return out


def x_of(frame: int, length: int, left: float, width: float) -> float:
    """Where a frame sits across the picture (frame 0 at the left, the last frame's end at the right)."""
    return left + width * max(0, min(length, frame)) / max(1, length)
