"""Resolve FX Beauty (0.225.0): skin-like flat areas are smoothed (an edge-keeping bilateral blur) while strong
edges stay sharp, and Amount mixes the smoothed picture over the original: noise falls a lot at 100, part way at 50,
and 0 leaves the clip alone. Read from real renders."""
import random

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, effects, fx
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def skin(qapp, tmp_path):
    """A speckled mid tone on the left (texture to smooth), a clean dark / light edge at x 240."""
    rnd = random.Random(3)
    img = QImage(W, H, QImage.Format.Format_RGB32)
    for y in range(H):
        for x in range(W):
            if x < 240:
                v = 150 + rnd.randint(-18, 18)
                img.setPixel(x, y, QColor(v, v, v).rgb())
            else:
                img.setPixel(x, y, QColor(220, 220, 220).rgb() if x >= 280 else QColor(60, 60, 60).rgb())
    path = tmp_path / "skin.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("beauty"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float).mean(axis=2)


def noise(img):
    return float(img[40:140, 40:200].std())


def test_smooths_texture_and_keeps_edges(eng, skin):
    plain = render(eng, skin)
    full = render(eng, skin, amount=100.0, smoothing=8.0)
    half = render(eng, skin, amount=50.0, smoothing=8.0)
    assert noise(full) < noise(plain) * 0.6
    assert noise(full) < noise(half) < noise(plain)
    step = lambda img: img[90, 282] - img[90, 278]
    assert step(full) > step(plain) * 0.8                       # the clean edge stays sharp
    assert abs(full[40:140, 40:200].mean() - plain[40:140, 40:200].mean()) < 3


def test_no_amount_is_left_out():
    clip = type("C", (), {"props": {"fx": [dict(fx.new("beauty"), amount=0.0)]}})()
    assert fx.filters(clip) == []


def test_listed_with_the_effects():
    assert "fx.beauty" in effects.TABS["EFFECTS"]
