"""Resolve's Camera Shake (0.132.0): a bright square's centre read back from the built timeline moves where
fx.shake_path says (zoomed by fx.shake_zoom), never shows an edge, and the same clip always shakes the same way."""
import math

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture
def square(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(60, 60, 60))
    p = QPainter(img)
    p.fillRect(W // 2 - 10, H // 2 - 10, 20, 20, QColor(250, 250, 250))
    p.end()
    path = tmp_path / "square.png"
    assert img.save(str(path))
    return path


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def rgb(producer, n):
    pic = producer.picture(n)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def centre(a):
    ys, xs = np.nonzero(a.min(axis=2) > 200)
    return xs.mean(), ys.mean()


def test_the_path_is_smooth_bounded_and_repeatable():
    e = {**fx.new("shake"), "amount": 100.0, "rotation": 100.0}
    ts = [i / 25 for i in range(250)]
    a = fx.shake_path(e, 7, ts)
    assert a == fx.shake_path(e, 7, ts) and a != fx.shake_path(e, 8, ts)
    assert max(abs(dx) for dx, _dy, _r in a) <= fx.SHAKE_MOVE + 1e-9
    assert max(abs(r) for _dx, _dy, r in a) <= fx.SHAKE_TURN + 1e-9
    assert max(abs(a[i + 1][0] - a[i][0]) for i in range(len(a) - 1)) < fx.SHAKE_MOVE / 2       # smooth
    assert max(abs(dx) for dx, _dy, _r in a) > fx.SHAKE_MOVE / 3                                # and it moves
    off = {**e, "amount": 0.0, "rotation": 0.0}
    assert fx.filters(type("C", (), {"props": {"fx": [off]}, "get": lambda s, k, d=None: s.props.get(k, d)})()) == []


def test_the_render_moves_the_picture_along_the_path(eng, square):
    p = Project(W, H)
    m = p.add_media(str(square), build.probe(eng, str(square)))
    c = p.place(m.id, "v1", None, 0, 0, 49)[0]
    plain = rgb(build.Timeline(eng, p).producer, 0)
    x0, y0 = centre(plain)
    e = {**fx.new("shake"), "amount": 100.0, "speed": 30.0, "rotation": 0.0}
    c.props["fx"] = [e]
    tl = build.Timeline(eng, p)
    z = fx.shake_zoom(e, W / H)
    path = fx.shake_path(e, fx.shake_seed(c), [n / 25 for n in range(50)])
    moved = 0
    for n in (0, 12, 25, 37, 49):
        a = rgb(tl.producer, n)
        x, y = centre(a)
        dx, dy, _deg = path[n]
        assert abs(x - (W / 2 + (x0 - W / 2) * z + dx * H)) < 1.5, n
        assert abs(y - (H / 2 + (y0 - H / 2) * z + dy * H)) < 1.5, n
        assert a[:2].min() >= 40 and a[-2:].min() >= 40 and a[:, :2].min() >= 40 and a[:, -2:].min() >= 40   # no edge
        moved = max(moved, math.hypot(x - x0, y - y0))
    assert moved > 2


def test_turning_never_shows_an_edge(eng, square):
    p = Project(W, H)
    m = p.add_media(str(square), build.probe(eng, str(square)))
    c = p.place(m.id, "v1", None, 0, 0, 99)[0]
    c.props["fx"] = [{**fx.new("shake"), "amount": 100.0, "speed": 100.0, "rotation": 100.0}]
    tl = build.Timeline(eng, p)
    for n in range(0, 100, 7):
        a = rgb(tl.producer, n)
        border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
        assert border.min() >= 40, n
