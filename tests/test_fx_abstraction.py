"""Resolve's Abstraction (0.206.0): the picture comes out in at most Colours colours, smoothed by Smoothing, and the
same on every frame of a still shot. Read back from the built timeline."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter
from test_fx_flicker_emboss import H, W, eng, one_clip, rgb  # noqa: F401

from pr7ve import build, effects, fx


@pytest.fixture
def ramp(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, W, 0)
    g.setColorAt(0, QColor(200, 40, 40))
    g.setColorAt(1, QColor(240, 160, 60))
    p.fillRect(0, 0, W, H, g)
    p.fillRect(100, 60, 80, 60, QColor(246, 238, 234))
    p.end()
    path = tmp_path / "ramp.png"
    assert img.save(str(path))
    return path


def colours(a):
    return len(np.unique(a.reshape(-1, 3), axis=0))


def render(eng, path, **params):
    p, clip = one_clip(eng, path)
    if params:
        fx.add(p, clip.id, "abstraction")
        fx.change(p, clip.id, 0, **params)
    tl = build.Timeline(eng, p)
    out = [rgb(tl.producer, n) for n in (3, 20)]
    tl.close()
    return out


def test_few_colours_and_steady(eng, ramp):
    dry = render(eng, ramp)[0]
    assert colours(dry) > 100
    a, b = render(eng, ramp, smooth=0, colors=4)
    assert colours(a) <= 6                      # 4 colours (4:2:2 edges may add a couple)
    assert np.abs(a - b).max() <= 2             # the same on every frame
    assert np.abs(a[90, 140] - [246, 238, 234]).max() < 25     # the pearl box keeps its colour


def test_more_colours_keep_more(eng, ramp):
    few = colours(render(eng, ramp, smooth=0, colors=3)[0])
    many = colours(render(eng, ramp, smooth=0, colors=16)[0])
    assert many > few


def test_smoothing_rounds_off_small_detail(eng, tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(200, 40, 40))
    p = QPainter(img)
    for x in range(0, W, 8):
        p.fillRect(x, 80, 2, 2, QColor(246, 238, 234))          # specks a median of radius 2+ removes
    p.end()
    path = tmp_path / "specks.png"
    img.save(str(path))
    plain = render(eng, path, smooth=0, colors=8)[0]
    smooth = render(eng, path, smooth=4, colors=8)[0]
    assert (plain[78:84] > 200).all(axis=2).sum() > 20
    assert (smooth[78:84] > 200).all(axis=2).sum() == 0


def test_listed():
    assert "fx.abstraction" in effects.TABS["EFFECTS"] and not fx.is_audio("abstraction")
