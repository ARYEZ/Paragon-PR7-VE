"""Real media for the tests, written once per session by the engine itself (FFmpeg through MLT's avformat)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pr7ve import mlt  # noqa: E402

W, H, FPS = 320, 180, (25, 1)


def band(n: int) -> tuple[int, int, int]:
    """The colour of source frame n in a `bands` clip: a new colour every 10 frames."""
    i = n // 10
    return (40 + 20 * i) % 256, 200 - 15 * i, 60


def close_to(px, rgb, tol=28):
    return all(abs(a - b) <= tol for a, b in zip(px[:3], rgb))


def _write(path, segments, freq):
    eng = mlt.Engine(W, H, FPS)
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
        tl.render(path, crf=12, **({} if freq else {"an": 1}))     # no tone: a file with no sound at all
    finally:
        eng.close()


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    """bands.mp4: 100 frames in 10 colour bands with a 440 Hz tone; red.mp4 / blue.mp4: 60 frames, 880 Hz / no sound track."""
    d = tmp_path_factory.mktemp("media")
    out = {}
    hexes = ["#%02x%02x%02x" % band(n) for n in range(0, 100, 10)]
    out["bands"] = d / "bands.mp4"
    _write(out["bands"], [(h, 10) for h in hexes], 440)
    out["red"] = d / "red.mp4"
    _write(out["red"], [("#ff0000", 60)], 880)
    out["blue"] = d / "blue.mp4"
    _write(out["blue"], [("#0000ff", 60)], None)
    return out


@pytest.fixture
def eng():
    e = mlt.Engine(W, H, FPS)
    yield e
    e.close()
