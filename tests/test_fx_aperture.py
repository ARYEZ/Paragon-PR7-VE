"""Resolve FX Aperture Diffraction (0.228.0): a bright light grows star-shaped streaks, as a lens' iris blades draw
them: light along each arm (6 blades = 3 lines through the light), none between arms, the star turns with Rotation,
an odd blade count doubles the spikes, a Threshold above the light or Brightness 0 changes nothing, and the dark
background stays dark. Read from real renders."""
import math

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
BG = 20
CX, CY = 160, 90


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def light(qapp, tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(BG, BG, BG))
    q = QPainter(img)
    q.setBrush(QColor(235, 235, 235))
    q.setPen(QColor(235, 235, 235))
    q.drawEllipse(CX - 5, CY - 5, 10, 10)
    q.end()
    path = tmp_path / "light.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params is not None:
        c.props["fx"] = [{**fx.new("aperture"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float).mean(axis=2)


def along(a, degrees, dist):
    """The picture's level `dist` px from the light, at an angle (0 = right, anticlockwise)."""
    x = CX + dist * math.cos(math.radians(degrees))
    y = CY - dist * math.sin(math.radians(degrees))
    return a[int(round(y)), int(round(x))]


def test_streaks_run_along_the_arms_and_not_between(eng, light):
    a = render(eng, light, brightness=150.0, length=60.0)
    for arm in (0, 60, 120, 180, 240, 300):                     # six blades: three lines, six spikes
        assert along(a, arm, 25) > BG + 25, arm
    for between in (30, 90, 150, 210, 270, 330):
        assert along(a, between, 25) < BG + 6, between
    assert abs(a[10, 10] - BG) <= 2 and abs(a[170, 310] - BG) <= 2


def test_rotation_turns_the_star(eng, light):
    a = render(eng, light, brightness=150.0, length=60.0, rotation=30.0)
    assert along(a, 30, 25) > BG + 25
    assert along(a, 0, 25) < BG + 6


def test_an_odd_number_of_blades_doubles_the_spikes(eng, light):
    a = render(eng, light, brightness=150.0, length=60.0, blades=5.0)
    for i in range(10):                                         # five blades: ten spikes, 36 degrees apart
        assert along(a, 36 * i, 22) > BG + 20, 36 * i
    assert fx.aperture_arms(5, 0) == [0.0, 36.0, 72.0, 108.0, 144.0]
    assert fx.aperture_arms(8, 10) == [10.0, 55.0, 100.0, 145.0]


def test_longer_rays_reach_further(eng, light):
    short = render(eng, light, brightness=150.0, length=20.0)
    long = render(eng, light, brightness=150.0, length=80.0)
    assert along(short, 0, 50) < BG + 4
    assert along(long, 0, 50) > BG + 10


def test_threshold_above_the_light_and_brightness_zero_change_nothing(eng, light):
    plain = render(eng, light, brightness=0.0)
    assert fx.aperture({**fx.new("aperture"), "brightness": 0.0}, H) == []           # no filters at all
    assert along(plain, 0, 25) < BG + 2
    high = render(eng, light, brightness=150.0, threshold=100.0)
    assert along(high, 0, 25) < BG + 2


def test_the_tile_draws(qapp):
    img = effects.preview("fx.aperture")
    assert not img.isNull()


def test_a_streak_is_continuous_not_beaded(eng, light):
    a = render(eng, light, brightness=150.0, length=80.0)       # the samples 9 px apart, the light 10 px wide
    levels = [along(a, 0, d) for d in range(8, 41)]
    assert min(levels) > BG + 8
    assert all(lv >= levels[-1] - 2 for lv in levels)          # brightest near the light, never a gap on the way
