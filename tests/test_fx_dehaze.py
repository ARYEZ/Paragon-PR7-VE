"""Resolve FX Dehaze (0.234.0): a picture hazed towards a light grey comes back to its colours (the dark channel
prior worked out per pixel in one geq); Strength 0 leaves it alone; a clean dark picture isn't harmed. Real renders."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
HAZE = 235                       # the haze's grey, as the effect's default Haze level reads it
RED, ORANGE, GROUND = (200, 30, 50), (210, 110, 30), (40, 30, 35)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def picture(tmp_path, name, haze, colours=(GROUND, RED, ORANGE)):
    ground, red, orange = colours
    img = QImage(W, H, QImage.Format.Format_RGB32)
    q = QPainter(img)
    mix = lambda c: QColor(*(round(v * (1 - haze) + HAZE * haze) for v in c))
    q.fillRect(0, 0, W, H, mix(ground))
    q.fillRect(40, 40, 100, 80, mix(red))
    q.fillRect(180, 40, 100, 80, mix(orange))
    q.end()
    path = tmp_path / name
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("dehaze"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def test_haze_is_lifted_back_to_the_colours(eng, tmp_path):
    hazy = picture(tmp_path, "hazy.png", 0.5)
    before = render(eng, hazy)
    after = render(eng, hazy, strength=100.0, haze=92.0)
    for (x, y), want in (((90, 80), RED), ((230, 80), ORANGE), ((10, 10), GROUND)):
        assert np.abs(before[y, x] - want).max() > 60               # really hazed
        assert np.abs(after[y, x] - want).max() < 20, ((x, y), after[y, x], want)
    sat = lambda c: c.max() - c.min()
    assert sat(after[80, 90]) > sat(before[80, 90]) * 1.8        # colour back


def test_strength_zero_and_a_clear_picture(eng, tmp_path):
    hazy = picture(tmp_path, "hazy.png", 0.5)
    assert fx.dehaze({**fx.new("dehaze"), "strength": 0.0}) == []
    assert np.abs(render(eng, hazy, strength=0.0) - render(eng, hazy)).max() <= 1
    # a clear scene: every colour has a channel near black (the dark channel prior's premise), so nothing to lift
    clear = picture(tmp_path, "clear.png", 0.0, ((40, 2, 20), (200, 0, 40), (210, 110, 0)))
    a, b = render(eng, clear), render(eng, clear, strength=100.0, haze=92.0)
    assert np.abs(a - b).max() < 8


def test_half_strength_is_in_between(eng, tmp_path):
    hazy = picture(tmp_path, "hazy.png", 0.5)
    before, half, full = (render(eng, hazy, **k) for k in ({}, {"strength": 50.0, "haze": 92.0},
                                                            {"strength": 100.0, "haze": 92.0}))
    off = lambda a: float(np.abs(a[80, 90] - RED).max())
    assert off(full) < off(half) < off(before)


def test_the_tile_draws(qapp):
    assert not effects.preview("fx.dehaze").isNull()
