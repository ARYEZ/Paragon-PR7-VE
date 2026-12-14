"""Resolve FX Dead Pixel Fixer (0.229.0): single stuck (white) and dead (black) pixels take their neighbours' level,
while a gradient, a hard edge and a one-pixel line are left as they were; a Threshold above a dot's difference keeps
it. Read from real renders."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
STUCK = [(40, 40), (200, 60), (150, 150)]
DEAD = [(100, 120), (260, 30)]
LINE_X = 240


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def sensor(qapp, tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    q = QPainter(img)
    g = QLinearGradient(0, 0, W, 0)
    g.setColorAt(0, QColor(70, 70, 70))
    g.setColorAt(1, QColor(150, 150, 150))
    q.fillRect(0, 0, W, H, g)
    q.fillRect(0, 160, W, 20, QColor(30, 30, 30))              # a hard edge at y = 160
    q.fillRect(LINE_X, 0, 1, 150, QColor(220, 220, 220))       # a one-pixel line
    q.end()
    for x, y in STUCK:
        img.setPixelColor(x, y, QColor(255, 255, 255))
    for x, y in DEAD:
        img.setPixelColor(x, y, QColor(0, 0, 0))
    path = tmp_path / "sensor.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("dead_pixel"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float).mean(axis=2)


def around(a, x, y):
    ring = [a[y + dy, x + dx] for dy in (-2, 2) for dx in (-2, 0, 2)]
    return float(np.mean(ring))


def test_stuck_and_dead_pixels_are_filled_in(eng, sensor):
    plain = render(eng, sensor)
    fixed = render(eng, sensor, threshold=15.0)
    for x, y in STUCK:
        assert plain[y, x] > around(plain, x, y) + 60                # really there before
        assert abs(fixed[y, x] - around(fixed, x, y)) < 12, (x, y)
    for x, y in DEAD:
        assert plain[y, x] < around(plain, x, y) - 40
        assert abs(fixed[y, x] - around(fixed, x, y)) < 12, (x, y)


def test_gradient_edge_and_a_thin_line_are_left_alone(eng, sensor):
    plain = render(eng, sensor)
    fixed = render(eng, sensor, threshold=15.0)
    keep = np.ones_like(plain, dtype=bool)
    for x, y in STUCK + DEAD:
        keep[y - 2:y + 3, x - 2:x + 3] = False
    assert np.abs(fixed - plain)[keep].max() <= 3
    assert fixed[80, LINE_X] > fixed[80, LINE_X - 3] + 60            # the line survives
    assert abs(fixed[158, 100] - plain[158, 100]) <= 2 and abs(fixed[162, 100] - plain[162, 100]) <= 2


def test_a_threshold_above_the_dot_keeps_it(eng, sensor):
    fixed = render(eng, sensor, threshold=100.0)
    x, y = STUCK[0]
    assert fixed[y, x] > around(fixed, x, y) + 60


def test_the_tile_draws(qapp):
    assert not effects.preview("fx.dead_pixel").isNull()
