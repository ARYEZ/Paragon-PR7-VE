"""Resolve's Grid (0.192.0): lines over the picture in square cells, drawn by overlays.py and laid on by MLT's
watermark; Cells, Line width, Opacity, Offset and Line colour change what's drawn; Opacity 0 draws nothing; a render at
another size keeps the lines in the same places."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, fx, overlays
from pr7ve.project import Project

W, H = 320, 180
RED = "#E8264A"


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def grey(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(110, 110, 110))
    path = tmp_path / "grey.png"
    assert img.save(str(path))
    return path


def render(eng, path, size=(W, H), **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("grid"), "color": RED, **params}]
    pic = build.Timeline(eng, p).producer.picture(5, *size)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


# 4 px lines: MLT composites in 4:2:2 (a pixel pair shares its colour), so a thinner line straddling two pairs smears
def red(px) -> bool:
    return px[0] > 200 and px[1] < 80


def test_lines_every_cell(eng, grey):
    img = render(eng, grey, cells=8.0, width=4.0, opacity=100.0)    # a cell is 40 px: lines at x 40, 80 ... / y 40 ...
    for x in (40, 80, 160, 280):
        assert red(img[20, x]), x
    assert not red(img[20, 60]) and abs(img[20, 60].mean() - 110) <= 2   # between lines: the picture
    for y in (40, 80, 120, 160):
        assert red(img[y, 20]), y
    assert not red(img[60, 20])


def test_opacity_offset_and_off(eng, grey):
    plain = render(eng, grey)
    half = render(eng, grey, cells=8.0, width=4.0, opacity=50.0)
    assert 140 < half[20, 40][0] < 200 and not red(half[20, 40])      # a mix of red and grey
    moved = render(eng, grey, cells=8.0, width=4.0, opacity=100.0, offset_x=50.0)
    assert red(moved[20, 60]) and not red(moved[20, 40])              # half a cell along
    assert np.abs(render(eng, grey, opacity=0.0) - plain).max() <= 2


def test_a_larger_render_keeps_the_places(eng, grey):
    img = render(eng, grey, size=(640, 360), cells=8.0, width=4.0, opacity=100.0)
    assert red(img[40, 80]) and red(img[80, 40]) and not red(img[40, 120])


def test_the_drawing_is_cached(tmp_path, monkeypatch):
    monkeypatch.setenv("PR7VE_LUMAS", str(tmp_path))
    e = {**fx.new("grid"), "color": RED}
    a = overlays.file(e, W, H, 1.0)
    assert overlays.file(dict(e), W, H, 1.0) == a
    assert overlays.file({**e, "cells": 4.0}, W, H, 1.0) != a
    pic = QImage(a)
    assert pic.width() == W and pic.height() == H and pic.hasAlphaChannel()
