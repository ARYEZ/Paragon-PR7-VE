"""Resolve FX Transform (0.309.0): a dot moves where `transform_point` says for zoom, pan / tilt and rotation; the
see-through edge shows the track below outside the picture, stretch / repeat / mirror fill it; neutral = no filter.
Real renders over a pearl track."""
import math

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
BACK, DOT, PEARL = (30, 26, 28), (230, 40, 60), (246, 238, 234)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def render(eng, tmp_path, dot=(200, 60), **params):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*BACK))
    q = QPainter(img)
    q.fillRect(dot[0] - 6, dot[1] - 6, 12, 12, QColor(*DOT))
    q.fillRect(0, 0, 40, H, QColor(*PEARL[::-1]))      # a left band, for the edge rules
    q.end()
    top = tmp_path / "card.png"
    assert img.save(str(top))
    under = QImage(W, H, QImage.Format.Format_RGB32)
    under.fill(QColor(*PEARL))
    assert under.save(str(tmp_path / "under.png"))
    p = Project(W, H)
    v2 = p.add_track("video").id
    m = p.add_media(str(tmp_path / "under.png"), build.probe(eng, str(tmp_path / "under.png")))
    p.place(m.id, "v1", None, 0, 0, 24)
    m = p.add_media(str(top), build.probe(eng, str(top)))
    c = p.place(m.id, v2, None, 0, 0, 24)[0]
    c.props["fx"] = [{**fx.new("transform_fx"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def red_centre(img):
    mask = (img[..., 0] > 150) & (img[..., 1] < 110)
    ys, xs = np.nonzero(mask)
    assert len(xs) > 20
    return xs.mean(), ys.mean()


def where(e, dot):
    """Where the dot lands: the forward move, found by searching `transform_point` for the output pixel."""
    best = min(((x, y) for x in range(W) for y in range(H)),
               key=lambda q: math.dist(fx.transform_point(e, W, H, q[0] + 0.5, q[1] + 0.5), dot))
    return best


@pytest.mark.parametrize("params", [dict(zoom=150.0), dict(x=20.0, y=10.0), dict(angle=30.0),
                                    dict(zoom=80.0, angle=-45.0, x=-10.0)])
def test_the_dot_moves_where_the_rule_says(eng, tmp_path, params):
    e = {**fx.new("transform_fx"), **params}
    got = red_centre(render(eng, tmp_path, **params))
    want = where(e, (200, 60))
    assert math.dist(got, want) < 3, (got, want)


def test_rotate_turns_anticlockwise(eng, tmp_path):
    x, y = red_centre(render(eng, tmp_path, angle=90.0))
    assert x < W / 2 + 10 and y < H / 2                 # upper right of the middle turned to upper left


def test_see_through_edges_show_the_track_below(eng, tmp_path):
    img = render(eng, tmp_path, zoom=50.0)
    assert np.abs(img[5, 5] - PEARL).max() < 12          # outside the shrunk picture
    assert np.abs(img[H // 2, W // 2] - BACK).max() < 12


def test_repeat_and_mirror_fill_the_frame(eng, tmp_path):
    rep = render(eng, tmp_path, zoom=50.0, edges=2.0)
    mir = render(eng, tmp_path, zoom=50.0, edges=3.0)
    # the shrunk picture spans x 80..240; its left band (x 80..100) repeats at 240..260 and mirrors at 60..80
    assert np.abs(rep[H // 2, 250] - PEARL[::-1]).max() < 20
    assert np.abs(mir[H // 2, 70] - PEARL[::-1]).max() < 20
    assert np.abs(rep[H // 2, 70] - BACK).max() < 20
    assert np.abs(rep[5, 5] - PEARL).max() > 20         # nothing see-through


def test_neutral_adds_no_filter():
    assert fx.transform_fx(fx.new("transform_fx")) == []
