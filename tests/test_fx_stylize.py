"""Resolve FX Stylize (0.361.0): a smooth gradient comes out in a few flat colour bands and a shape's edge gets a dark
line; Outlines 0 draws none. Real renders through MLT."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter

from pr7ve import build, fx, mlt
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def picture(tmp_path):
    """A grey ramp from left to right, with a red block on it."""
    img = QImage(W, H, QImage.Format.Format_RGB32)
    q = QPainter(img)
    g = QLinearGradient(0, 0, W, 0)
    g.setColorAt(0, QColor(20, 20, 20))
    g.setColorAt(1, QColor(235, 235, 235))
    q.fillRect(0, 0, W, H, g)
    q.fillRect(200, 60, 80, 60, QColor(210, 40, 50))
    q.end()
    path = tmp_path / "ramp.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("stylize"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def test_bands_and_outlines(eng, picture):
    plain = render(eng, picture)
    out = render(eng, picture, levels=4.0, smooth=0.0, outline=100.0)
    row = out[30, 10:190, 1]                                        # the ramp's grey, away from the block
    assert len(np.unique(plain[30, 10:190, 1])) > 40
    steps = np.unique(row)
    assert len([v for v in steps if (row == v).sum() >= 8]) <= 5, steps   # a few flat bands (edges soften one or two)
    assert abs(int(out[30, 15, 1]) - 0) <= 12                       # the darkest band is black
    edge = out[90, 196:205].max(axis=1).min()                       # the block's left edge: a dark line
    assert edge < 60 and plain[90, 196:205].max(axis=1).min() > 80
    inside = out[90, 240]
    assert inside[0] > 150 and inside[1] < 100                      # the block's red stays red inside


def test_outlines_off_and_band_maths(eng, picture):
    out = render(eng, picture, levels=4.0, smooth=0.0, outline=0.0)
    assert out[90, 196:205].max(axis=1).min() > 60                  # no line
    assert [fx.stylize_band(v, 4) for v in (0, 63, 64, 128, 200, 255)] == [0, 0, 85, 170, 255, 255]
    assert fx.stylize_line(0.0, 100) == 0 and fx.stylize_line(1.0, 100) == 1.0 and fx.stylize_line(1.0, 50) == 0.5
    assert [f[0] for f in fx.stylize({**fx.new("stylize"), "smooth": 3.0}, 1.0)] == ["avfilter.median", "avfilter.geq"]
