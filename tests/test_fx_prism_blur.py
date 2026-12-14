"""Resolve's Prism Blur (0.195.0): the colours of a white bar split apart along the angle (red one way, blue the
other) and soften; Spread 0 and Blur 0 leave the picture as it was."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def bar(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    q = QPainter(img)
    q.fillRect(150, 0, 20, H, QColor(255, 255, 255))     # an upright white bar, x 150..169
    q.fillRect(0, 80, W, 20, QColor(255, 255, 255))      # and a lying one, y 80..99
    q.end()
    path = tmp_path / "bar.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("prism_blur"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def test_colours_split_along_the_angle(eng, bar):
    img = render(eng, bar, blur=0.0, spread=8.0, angle=0.0)
    right, left = img[30, 174], img[30, 146]               # beside the upright bar, away from the lying one
    assert right[0] > 150 and right[2] < 60                # red moved right
    assert left[2] > 150 and left[0] < 60                  # blue moved left
    assert img[30, 160].min() > 200                        # the middle stays white
    up = render(eng, bar, blur=0.0, spread=8.0, angle=90.0)
    assert up[76, 30][0] > 150 and up[76, 30][2] < 60      # 90 degrees: red moved up
    assert up[103, 30][2] > 150 and up[103, 30][0] < 60


def test_blur_and_off(eng, bar):
    plain = render(eng, bar)
    soft = render(eng, bar, blur=50.0, spread=0.0)
    assert 20 < soft[30, 145].mean() < 200                 # the edge spreads
    assert np.abs(render(eng, bar, blur=0.0, spread=0.0) - plain).max() <= 2
