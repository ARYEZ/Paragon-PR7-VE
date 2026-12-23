"""Resolve FX Relight (0.443.0), without a depth model: a coloured light brightens what's near it and falls off with
distance; a brightness slope facing the light catches more of it (Surface); Intensity 0 leaves the picture alone.
Real renders, checked against `fx.relight_gain`."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter

from pr7ve import build, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
GREY = (110, 110, 110)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def picture(tmp, name, ramp=False):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    q = QPainter(img)
    if ramp:                                               # dark left, light right, a 20 px slope in the middle
        g = QLinearGradient(150, 0, 170, 0)
        g.setColorAt(0, QColor(40, 40, 40))
        g.setColorAt(1, QColor(200, 200, 200))
        q.fillRect(0, 0, W, H, g)
    else:
        q.fillRect(0, 0, W, H, QColor(*GREY))
    q.end()
    path = tmp / name
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    c.props["fx"] = [{**fx.new("relight"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def test_light_falls_off_from_its_place(eng, tmp_path):
    flat = picture(tmp_path, "flat.png")
    e = {**fx.new("relight"), "x": -20.0, "y": 20.0, "radius": 40.0, "intensity": 100.0, "color": "#FFFFFF"}
    out = render(eng, flat, **{k: e[k] for k in ("x", "y", "radius", "intensity", "color")})
    lx, ly = fx.relight_light(e, W, H)
    assert (round(lx), round(ly)) == (96, 54)
    for x, y in ((96, 54), (160, 90), (300, 170)):
        want = min(255, GREY[0] * (1 + fx.relight_gain(e, x, y, W, H)))
        assert abs(out[y, x, 0] - want) < 6, (x, y, out[y, x], want)
    assert out[54, 96, 0] > GREY[0] * 1.8 and abs(out[170, 300, 0] - GREY[0]) < 6
    warm = render(eng, flat, x=-20.0, y=20.0, radius=40.0, intensity=100.0, color="#FFC080")
    r, g, b = warm[54, 96]
    assert r > g > b                                       # the light's colour


def test_surface_and_off(eng, tmp_path):
    ramp = picture(tmp_path, "ramp.png", ramp=True)
    plain = render(eng, ramp, intensity=0.0)
    assert fx.relight({**fx.new("relight"), "intensity": 0.0}) == []
    src = render(eng, ramp, intensity=0.0)
    assert np.abs(plain - src).max() == 0
    # the light to the right: the ramp rises towards it, so it faces it and catches more with Surface on
    flat = render(eng, ramp, x=40.0, y=0.0, radius=60.0, intensity=60.0, surface=0.0, color="#FFFFFF")
    surf = render(eng, ramp, x=40.0, y=0.0, radius=60.0, intensity=60.0, surface=100.0, color="#FFFFFF")
    assert surf[90, 160, 0] > flat[90, 160, 0] + 4
    # and from the left the same slope faces away: less light than with Surface off
    flat_l = render(eng, ramp, x=-40.0, y=0.0, radius=60.0, intensity=60.0, surface=0.0, color="#FFFFFF")
    surf_l = render(eng, ramp, x=-40.0, y=0.0, radius=60.0, intensity=60.0, surface=100.0, color="#FFFFFF")
    assert surf_l[90, 160, 0] < flat_l[90, 160, 0] - 4
