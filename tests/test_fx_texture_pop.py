"""Resolve's Texture Pop (0.326.0): fine texture (a weave, skin, foliage) gets more contrast while flat areas stay as
they were; Amount 0 changes nothing. Measured on real frames from MLT."""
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
def card(tmp_path):
    """Flat grey on the left, a faint 2 px weave on the right: texture to pop and an area that must stay flat."""
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(120, 120, 120))
    q = QPainter(img)
    for x in range(160, W, 4):
        q.fillRect(x, 0, 2, H, QColor(132, 132, 132))
    q.end()
    path = tmp_path / "weave.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("texture_pop"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def weave(img):
    """The weave's contrast: the spread of the grey along a row in the textured half."""
    row = img[90, 200:280].mean(axis=1)
    return row.max() - row.min()


def test_texture_pops_and_flat_areas_stay(eng, card):
    plain = render(eng, card)
    popped = render(eng, card, amount=80.0, size=0.0)
    assert weave(popped) > weave(plain) + 8
    assert abs(popped[90, 60].mean() - plain[90, 60].mean()) <= 2      # the flat half
    s = popped[90, 201]
    assert max(s) - min(s) <= 3                                         # grey stays grey


def test_amount(eng, card):
    plain = render(eng, card)
    assert np.abs(render(eng, card, amount=0.0) - plain).max() <= 1
    assert weave(render(eng, card, amount=100.0, size=0.0)) > weave(render(eng, card, amount=30.0, size=0.0))


def test_sizes_are_fine_and_capped():
    assert fx.texture_size(0.0, 1.0) == 3
    assert fx.texture_size(100.0, 1.0) == fx.TEX_MAX
    assert fx.texture_size(100.0, 10.0) <= fx.grade.UNSHARP_MAX
    assert fx.texture_size(100.0, 1.0) < fx.pop_size(0.0, 1.0) * 2       # finer than Contrast Pop's


def test_listed_with_the_effects():
    assert "texture_pop" in fx.EFFECTS and not fx.is_audio("texture_pop")
    assert "fx.texture_pop" in effects.FX_KINDS
