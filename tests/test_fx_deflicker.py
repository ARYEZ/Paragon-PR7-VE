"""Resolve's Deflicker (0.217.0): a grey shot rendered with Flicker Addition jumps in brightness from frame to frame;
Deflicker measures each frame and evens it out (the frame-to-frame jumps shrink to a fraction), Strength 0 leaves it,
and a picture (a still) gets no filter."""
import statistics

import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, deflicker, fx
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture(scope="module")
def flickering(eng, tmp_path_factory, qapp):
    d = tmp_path_factory.mktemp("flicker")
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(128, 128, 128))
    img.save(str(d / "grey.png"))
    p = Project(W, H)
    m = p.add_media(str(d / "grey.png"), build.probe(eng, str(d / "grey.png")))
    c = p.place(getattr(m, "id", m), "v1", None, 0, 0, 75)[0]
    fx.change(p, c.id, fx.add(p, c.id, "flicker"), amount=100.0, speed=100.0)
    out = str(d / "flicker.mov")
    assert build.Timeline(eng, p).producer.render(out, None, None, vcodec="ffv1", acodec=None, an=1, f="mov")
    return out, str(d / "grey.png")


def steps(eng, path, **values):
    p = Project(W, H)
    m = p.add_media(path, build.probe(eng, path))
    c = p.place(getattr(m, "id", m), "v1", None, 0, 0, 70)[0]
    if values:
        fx.change(p, c.id, fx.add(p, c.id, "deflicker"), **values)
    tl = build.Timeline(eng, p)
    v = [tl.producer.picture(f).pixel(160, 90)[0] for f in range(5, 65)]
    return statistics.mean(abs(a - b) for a, b in zip(v, v[1:])), tl


def test_jumps_shrink(eng, flickering):
    raw, _ = steps(eng, flickering[0])
    fixed, _ = steps(eng, flickering[0], strength=100.0, smooth=9.0)
    assert raw > 8
    assert fixed < raw * 0.4


def test_strength_zero_leaves_it(eng, flickering):
    raw, _ = steps(eng, flickering[0])
    same, _ = steps(eng, flickering[0], strength=0.0)
    assert abs(same - raw) < 0.5


def test_gains_follow_the_running_mean():
    g = deflicker.gains([0.5, 0.25, 0.5, 1.0, 0.5], {"strength": 100.0, "smooth": 3.0})
    assert g[1] > 1.3 and g[3] < 0.8                        # the dark frame lifted, the bright one lowered
    half = deflicker.gains([0.5, 0.25, 0.5], {"strength": 50.0, "smooth": 3.0})
    assert abs((half[1] - 1) * 2 - (deflicker.gains([0.5, 0.25, 0.5], {"strength": 100.0, "smooth": 3.0})[1] - 1)) < 1e-9
    assert deflicker.level([1.0, 1.0]) is None


def test_no_filter_on_a_still(eng, flickering):
    p = Project(W, H)
    m = p.add_media(flickering[1], build.probe(eng, flickering[1]))
    c = p.place(getattr(m, "id", m), "v1", None, 0, 0, 20)[0]
    fx.add(p, c.id, "deflicker")
    tl = build.Timeline(eng, p)
    assert tl.deflicker_filter(c, fx.of(c)[0]) is None
