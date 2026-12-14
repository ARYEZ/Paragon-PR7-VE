"""Resolve FX Motion Trails (0.235.0): a moving white box leaves fading copies of itself behind it, the same on any
frame whichever way the playhead got there (earlier frames of the source laid under it, not a filter's memory).
Read from real renders of a moving box written here."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
SPEED = 8                         # the box moves this many pixels a frame, from x = 0
BOX = 24


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture(scope="module")
def moving(qapp, tmp_path_factory):
    folder = tmp_path_factory.mktemp("trails")
    img = QImage(BOX, BOX, QImage.Format.Format_RGB32)
    img.fill(QColor(255, 255, 255))
    png = folder / "box.png"
    assert img.save(str(png))
    e = mlt.Engine(W, H, (25, 1))
    try:
        pl = e.playlist()
        pl.append(e.media(str(png)), 0, 0)
        pl.repeat(0, 40)
        tl = e.tractor([e.colour("#000000", 40), pl])
        tl.plant(e.transition("affine", rect=f"0=0 {H // 2 - BOX // 2} {BOX} {BOX};39={39 * SPEED} "
                                                 f"{H // 2 - BOX // 2} {BOX} {BOX}", repeat_off=1), 0, 1)
        tl["out"] = 39
        path = folder / "moving.mp4"
        tl.render(str(path), crf=6, an=1)
    finally:
        e.close()
    return path


def timeline(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 39)[0]
    if params:
        c.props["fx"] = [{**fx.new("motion_trails"), **params}]
    return build.Timeline(eng, p)


def row(tl, n):
    pic = tl.producer.picture(n, W, H)
    a = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float).mean(axis=2)
    return a[H // 2]


def test_a_trail_follows_the_box(eng, moving):
    plain, trails = timeline(eng, moving), timeline(eng, moving, length=12.0, strength=100.0)
    n = 24
    x = n * SPEED                                             # the box's left edge now
    p, t = row(plain, n), row(trails, n)
    assert p[x + BOX // 2] > 200 and t[x + BOX // 2] > 200    # the box itself, full
    behind = x - 6 * SPEED + BOX // 2                         # where it was 6 frames ago
    assert p[behind] < 20                                     # nothing there without the effect
    assert t[behind] > 40                                     # a copy there with it
    assert t[x - 2 * SPEED + BOX // 2] > t[behind]            # newer copies brighter than older ones
    assert t[x + BOX + 10:].max() < 20                        # nothing ahead of the box
    assert t[max(0, x - 20 * SPEED - BOX)] < 20               # nothing past the trail's length


def test_the_same_frame_whatever_came_before(eng, moving):
    tl = timeline(eng, moving, length=12.0, strength=100.0)
    first = row(tl, 24)
    row(tl, 35)
    row(tl, 5)
    assert np.abs(row(tl, 24) - first).max() <= 2             # no memory of the frames played


def test_strength_zero_and_the_clip_start(eng, moving):
    from types import SimpleNamespace
    assert not fx.trails(SimpleNamespace(props={"fx": [{**fx.new("motion_trails"), "strength": 0.0}]}))
    plain, trails = timeline(eng, moving), timeline(eng, moving, length=12.0, strength=100.0)
    a, b = row(plain, 0), row(trails, 0)                      # the first frame: no earlier source frames to show
    assert np.abs(a - b).max() <= 6


def test_shorter_trails_end_sooner(eng, moving):
    long_, short = timeline(eng, moving, length=16.0, strength=100.0), timeline(eng, moving, length=4.0,
                                                                               strength=100.0)
    n = 30
    spot = n * SPEED - 10 * SPEED + BOX // 2                  # 10 frames back
    assert row(long_, n)[spot] > 30 and row(short, n)[spot] < 15


def test_the_tile_draws(qapp):
    assert not effects.preview("fx.motion_trails").isNull()
