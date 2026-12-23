"""Resolve FX Sky Replacement (0.384.0): a bright sky above dark ground takes the gradient (top colour at the top,
horizon colour near the horizon), the ground and a bright thing below the horizon stay, Mix 0 leaves it alone. Real
renders, checked against `fx.sky_colour` / `sky_weight`."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
SKY, GROUND, LAMP = (235, 232, 228), (40, 30, 35), (245, 240, 236)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    q = QPainter(img)
    q.fillRect(0, 0, W, 90, QColor(*SKY))                 # sky down to half way
    q.fillRect(0, 90, W, 90, QColor(*GROUND))
    q.fillRect(140, 130, 40, 30, QColor(*LAMP))           # a bright thing on the ground
    q.end()
    path = tmp_path_factory.mktemp("sky") / "scene.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params is not None:
        c.props["fx"] = [{**fx.new("sky_replace"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def test_the_sky_takes_the_gradient(eng, scene):
    e = {**fx.new("sky_replace"), "horizon": 55.0, "softness": 5.0}
    out = render(eng, scene, horizon=55.0, softness=5.0)
    for y in (5, 40, 75):
        want = np.array(fx.sky_colour(e, y / H))
        assert np.abs(out[y, 160] - want).max() < 14, (y, out[y, 160], want)
    assert np.abs(out[5, 160] - out[75, 160]).max() > 60          # a real gradient, top to horizon
    assert np.abs(out[120, 40] - GROUND).max() < 8                 # the ground kept
    assert np.abs(out[145, 160] - LAMP).max() < 8                  # bright, but below the horizon


def test_threshold_and_mix(eng, scene):
    plain = render(eng, scene, mix=0.0)
    assert fx.sky_replace({**fx.new("sky_replace"), "mix": 0.0}) == []
    assert np.abs(plain[40, 160] - SKY).max() < 8
    dim = render(eng, scene, threshold=100.0, softness=1.0)        # nothing that bright: the sky stays
    assert np.abs(dim[40, 160] - SKY).max() < 10
    half = render(eng, scene, horizon=55.0, softness=5.0, mix=50.0)
    e = {**fx.new("sky_replace"), "horizon": 55.0, "softness": 5.0}
    want = (np.array(SKY) + np.array(fx.sky_colour(e, 40 / H))) / 2
    assert np.abs(half[40, 160] - want).max() < 14
    assert fx.sky_weight(e, 0.95, 0.2) == pytest.approx(1.0)
    assert fx.sky_weight(e, 0.95, 0.8) == 0.0
