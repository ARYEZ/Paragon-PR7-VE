"""Resolve's Pencil Sketch (0.207.0): flat areas become white paper, edges dark grey strokes, no colour anywhere;
Line strength darkens the strokes, Ignore texture drops fine detail. Read back from the built timeline."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter
from test_fx_flicker_emboss import H, W, eng, one_clip, rgb  # noqa: F401

from pr7ve import build, effects, fx


@pytest.fixture
def shapes(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, W, 0)
    g.setColorAt(0, QColor(200, 40, 40))
    g.setColorAt(1, QColor(240, 160, 60))
    p.fillRect(0, 0, W, H, g)
    p.fillRect(100, 60, 80, 60, QColor(40, 20, 20))
    for x in range(10, 80, 6):
        p.fillRect(x, 150, 1, 1, QColor(246, 238, 234))        # one-pixel specks (texture)
    p.end()
    path = tmp_path / "shapes.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p, clip = one_clip(eng, path)
    fx.add(p, clip.id, "pencil")
    fx.change(p, clip.id, 0, **params)
    tl = build.Timeline(eng, p)
    a = rgb(tl.producer, 3)
    tl.close()
    return a


def test_paper_and_strokes(eng, shapes):
    a = render(eng, shapes, lines=40, smooth=0)
    assert (a[30, 30] > 225).all() and (a[90, 140] > 225).all()      # flat areas: white paper
    assert a[58:63, 120:160].min() < 80                                # the box's top edge: a dark stroke
    assert (a.max(axis=2) - a.min(axis=2)).max() <= 6                  # grey only


def test_line_strength_darkens(eng, shapes):
    light = render(eng, shapes, lines=0, smooth=0)[58:63, 120:160].min()
    dark = render(eng, shapes, lines=100, smooth=0)[58:63, 120:160].min()
    assert dark < light


def test_ignore_texture_drops_specks(eng, shapes):
    plain = render(eng, shapes, lines=60, smooth=0)[146:155, 8:80].min()
    soft = render(eng, shapes, lines=60, smooth=100)[146:155, 8:80].min()
    assert soft > plain + 40


def test_listed():
    assert "fx.pencil" in effects.TABS["EFFECTS"]
