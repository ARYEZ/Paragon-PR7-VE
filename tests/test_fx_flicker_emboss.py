"""Resolve's Flicker Addition and Emboss (0.134.0): the built timeline's brightness follows fx.flicker_levels frame
by frame (repeatable per clip), and Emboss turns a picture into grey relief: flat areas mid grey, edges light / dark."""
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


def picture(tmp_path, grey=None):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(110, 110, 110) if grey else QColor(200, 40, 40))
    if not grey:
        p = QPainter(img)
        p.fillRect(W // 2, 0, W // 2, H, QColor(40, 40, 200))
        p.end()
    path = tmp_path / ("grey.png" if grey else "split.png")
    assert img.save(str(path))
    return path


def rgb(producer, n):
    pic = producer.picture(n)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def one_clip(eng, path, frames=50):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, frames - 1)[0]
    return p, c


def test_levels_are_bounded_smooth_and_repeatable():
    e = {**fx.new("flicker"), "amount": 100.0, "speed": 50.0}
    ts = [i / 25 for i in range(250)]
    a = fx.flicker_levels(e, 3, ts)
    assert a == fx.flicker_levels(e, 3, ts) and a != fx.flicker_levels(e, 4, ts)
    assert min(a) >= 1 - fx.FLICKER_DEPTH - 1e-9 and max(a) <= 1 + fx.FLICKER_DEPTH + 1e-9
    assert max(a) - min(a) > fx.FLICKER_DEPTH                     # it really wavers
    assert fx.flicker_levels({**e, "amount": 0.0}, 3, ts) == [1.0] * len(ts)


def test_the_render_flickers_along_the_levels(eng, tmp_path):
    p, c = one_clip(eng, picture(tmp_path, grey=True))
    plain = rgb(build.Timeline(eng, p).producer, 0).mean()
    e = {**fx.new("flicker"), "amount": 80.0, "speed": 40.0}
    c.props["fx"] = [e]
    tl = build.Timeline(eng, p)
    levels = fx.flicker_levels(e, fx.shake_seed(c), [n / 25 for n in range(50)])
    seen = []
    for n in range(0, 50, 6):
        got = rgb(tl.producer, n).mean()
        assert abs(got - plain * levels[n]) < 6, (n, got, plain * levels[n])
        seen.append(got)
    assert max(seen) - min(seen) > 20
    again = build.Timeline(eng, p)
    assert abs(rgb(again.producer, 18).mean() - seen[3]) < 1      # the same clip flickers the same way


def test_emboss_is_grey_relief(eng, tmp_path):
    p, c = one_clip(eng, picture(tmp_path), frames=10)
    c.props["fx"] = [{**fx.new("emboss"), "strength": 100.0}]
    a = rgb(build.Timeline(eng, p).producer, 0)
    assert np.abs(a[:, :, 0] - a[:, :, 2]).max() <= 3             # no colour left
    flat = a[H // 2, 20:W // 2 - 20]
    assert np.abs(flat - 128).max() <= 4                          # flat areas mid grey
    edge = a[H // 2, W // 2 - 3: W // 2 + 3, 0]
    assert np.abs(edge - 128).max() > 20                          # the edge stands out
    c.props["fx"] = [{**fx.new("emboss"), "strength": 0.0}]
    assert fx.filters(c) == []
