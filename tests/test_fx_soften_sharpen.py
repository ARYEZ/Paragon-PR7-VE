"""Resolve FX Soften & Sharpen (0.224.0): three texture sizes, each sharpened (above 0) or softened (below 0) on its
own: an edge between two greys steepens with a positive Small Texture and flattens with a negative one, flat areas
stay as they were, and all three at 0 leave the clip alone."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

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
def card(qapp, tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(100, 100, 100))
    q = QPainter(img)
    q.fillRect(120, 50, 80, 80, QColor(160, 160, 160))
    q.end()
    path = tmp_path / "card.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("soften_sharpen"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def edge(img):
    return img[90, 120].mean() - img[90, 119].mean()


@pytest.mark.parametrize("size", ["small", "medium", "large"])
def test_each_size_sharpens_and_softens(eng, card, size):
    plain = render(eng, card)
    sharp = render(eng, card, **{size: 80.0})
    soft = render(eng, card, **{size: -80.0})
    assert edge(sharp) > edge(plain) + 8
    assert edge(soft) < edge(plain) - 8
    for img in (sharp, soft):
        assert abs(img[90, 30].mean() - plain[90, 30].mean()) <= 2         # flat grey far from the edge


def test_all_zero_is_left_out():
    clip = type("C", (), {"props": {"fx": [fx.new("soften_sharpen")]}})()
    assert fx.filters(clip) == []


def test_listed_with_the_effects():
    assert "fx.soften_sharpen" in effects.TABS["EFFECTS"]
