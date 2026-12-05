"""Test and demo media written by the engine itself (FFmpeg through MLT): colour bands that change every 10 frames,
so a frame's colour says which source frame it is, with a tone or with no sound track at all."""
from __future__ import annotations

from . import mlt


def band(n: int) -> tuple[int, int, int]:
    """The colour of source frame n in a `bands` clip: a new colour every 10 frames."""
    i = n // 10
    return (40 + 20 * i) % 256, 200 - 15 * i, 60


def write(path, segments, freq=None, size=(320, 180), fps=(25, 1)):
    """segments: [(colour "#rrggbb", frames)]; freq: a tone's Hz, or None for a file without sound."""
    eng = mlt.Engine(*size, fps)
    try:
        pl = eng.playlist()
        total = 0
        for colour, frames in segments:
            pl.append(eng.colour(colour, frames))
            total += frames
        tracks = [pl]
        if freq:
            tracks.append(eng.tone(freq, total))
        tl = eng.tractor(tracks)
        if freq:
            tl.plant(eng.transition("mix", always_active=1, sum=1), 0, 1)
        tl["out"] = total - 1
        tl.render(path, crf=12, **({} if freq else {"an": 1}))
    finally:
        eng.close()


def bands(path, frames=100, freq=440, size=(320, 180)):
    write(path, [("#%02x%02x%02x" % band(n), 10) for n in range(0, frames, 10)], freq, size)
