"""Resolve FX False Color (0.315.0): the clip's brightness painted in the viewer aid's bands (falsecolor.py, family
colours), the rest as dimmed grey; Mix 0 leaves the picture alone. Real renders of grey patches."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, falsecolor, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
LEVELS = (3, 13, 64, 112, 166, 242, 255)          # crushed, shadows, plain, middle grey, a stop over, highlights, clip


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def greys(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    q = QPainter(img)
    w = W // len(LEVELS)
    for i, v in enumerate(LEVELS):
        q.fillRect(i * w, 0, w + 1, H, QColor(v, v, v))
    q.end()
    path = tmp_path / "greys.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("false_color"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def middles(a):
    w = W // len(LEVELS)
    return [a[H // 2, i * w + w // 2] for i in range(len(LEVELS))]


def test_bands_as_the_viewer_paints_them(eng, greys):
    plain = render(eng, greys)
    shown = render(eng, greys, mix=100.0)
    for dry, wet in zip(middles(plain), middles(shown)):
        want = falsecolor.apply(np.round(dry).astype(np.uint8).reshape(1, 1, 3))[0, 0].astype(float)
        assert np.abs(wet - want).max() <= 10, (dry, wet, want)
    names = [falsecolor.band_of(v / 255) for v in LEVELS]
    assert names == ["Crushed", "Shadows", "", "Middle grey", "One stop over", "Highlights", "Clipping"]


def test_mix(eng, greys):
    assert fx.false_color({**fx.new("false_color"), "mix": 0.0}) == []
    plain = render(eng, greys)
    assert np.abs(render(eng, greys, mix=0.0) - plain).max() <= 1
    full = render(eng, greys, mix=100.0)
    half = render(eng, greys, mix=50.0)
    for d, h, f in zip(middles(plain), middles(half), middles(full)):
        assert np.abs(h - (d + f) / 2).max() <= 8, (d, h, f)
