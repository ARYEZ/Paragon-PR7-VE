"""Resolve FX Edge Detect (0.233.0): the outlines of shapes drawn light on black (a Sobel gradient of the luma as one
FFmpeg geq), with Strength, Threshold and Blend (the original kept under). Read from real renders."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
BOX = (80, 40, 120, 80)          # x, y, w, h of the red box


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def shot(qapp, tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    q = QPainter(img)
    q.fillRect(0, 0, W, H, QColor(30, 20, 25))
    q.fillRect(*BOX, QColor(220, 60, 40))
    q.fillRect(250, 60, 40, 60, QColor(54, 40, 46))            # a faint box: a small luma step
    q.end()
    path = tmp_path / "shot.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    c.props["fx"] = [{**fx.new("edge_detect"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def test_edges_light_on_black(eng, shot):
    a = render(eng, shot, strength=50.0, threshold=15.0, blend=0.0)
    x, y, w, h = BOX
    assert a[y + h // 2, x + w // 2].max() < 12                # flat inside: black
    assert a[10, 10].max() < 12                                # flat outside: black
    for px, py in ((x + w // 2, y), (x, y + h // 2), (x + w - 1, y + h // 2), (x + w // 2, y + h - 1)):
        near = a[py - 1:py + 2, px - 1:px + 2].mean(axis=2).max()
        assert near > 80, (px, py, near)                       # every side of the box outlined
    edge = a[y - 1:y + 2, x + w // 2]
    assert np.ptp(edge.max(axis=0)) < 10                       # grey: no tint on the lines


def test_threshold_drops_faint_edges(eng, shot):
    low = render(eng, shot, strength=50.0, threshold=0.0, blend=0.0)
    high = render(eng, shot, strength=50.0, threshold=40.0, blend=0.0)
    faint = lambda a: a[58:62, 255:285].mean(axis=2).max()     # the faint box's top edge
    assert faint(low) > 20 and faint(high) < 8
    assert high[BOX[1] - 1:BOX[1] + 2, 140].mean(axis=1).max() > 40     # the strong edge stays


def test_strength_brightens_the_lines(eng, shot):
    weak = render(eng, shot, strength=20.0, threshold=0.0, blend=0.0)
    strong = render(eng, shot, strength=80.0, threshold=0.0, blend=0.0)
    line = lambda a: a[58:62, 255:285].mean(axis=2).max()
    assert line(strong) > line(weak) * 2


def test_blend_keeps_the_picture_under(eng, shot):
    a = render(eng, shot, strength=50.0, threshold=15.0, blend=60.0)
    x, y, w, h = BOX
    inside = a[y + h // 2, x + w // 2]
    assert inside[0] > 100 and inside[0] > inside[2] + 60      # the red box shows through
    assert a[y - 1:y + 2, x + w // 2].mean(axis=1).max() > inside.mean()    # lines still lighter


def test_the_tile_draws(qapp):
    assert not effects.preview("fx.edge_detect").isNull()
