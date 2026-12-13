"""Resolve's Glow (0.139.0): a halo spreads from the bright parts only; the dark and middle parts stay as they were,
Spread widens the halo, Gain brightens it, and Gain 0 or the effect switched off leaves the picture unchanged."""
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
def lamp(tmp_path):
    """Onyx with a white square in the middle and a mid-grey square at the top left."""
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(20, 20, 20))
    q = QPainter(img)
    q.fillRect(140, 70, 40, 40, QColor(255, 255, 255))
    q.fillRect(20, 20, 60, 60, QColor(120, 120, 120))
    q.end()
    path = tmp_path / "lamp.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("glow"), **params}]
    pic = build.Timeline(eng, p).producer.picture(0)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def test_a_halo_around_the_bright_square_only(eng, lamp):
    plain = render(eng, lamp)
    lit = render(eng, lamp, threshold=70.0, spread=20.0, gain=100.0)
    assert lit[90, 132].mean() > plain[90, 132].mean() + 15      # just outside the white square: lit up
    assert abs(lit[90, 30].mean() - plain[90, 30].mean()) <= 2   # inside the grey square (below Threshold): as it was
    assert abs(lit[170, 300].mean() - plain[170, 300].mean()) <= 2   # a far corner: as it was
    assert lit[90, 160].mean() >= 250                            # the square itself stays white
    spread = lit[90, 132] - plain[90, 132]
    assert max(spread) - min(spread) <= 3                        # a white source glows white (no tint)


def test_spread_and_gain(eng, lamp):
    plain = render(eng, lamp)
    narrow = render(eng, lamp, spread=5.0)
    wide = render(eng, lamp, spread=40.0)
    x = 110                                                       # 30 px left of the square
    assert wide[90, x].mean() - plain[90, x].mean() > narrow[90, x].mean() - plain[90, x].mean() + 3
    soft = render(eng, lamp, gain=40.0)
    strong = render(eng, lamp, gain=250.0)
    assert strong[90, 132].mean() > soft[90, 132].mean() + 10


def test_nothing_when_gain_is_zero_or_switched_off(eng, lamp):
    plain = render(eng, lamp)
    assert np.abs(render(eng, lamp, gain=0.0) - plain).max() <= 1
    assert np.abs(render(eng, lamp, on=False) - plain).max() <= 1
    assert fx.glow({**fx.new("glow"), "gain": 0.0}, 1.0) == []


def test_the_bright_pass_levels():
    lv = fx.glow_levels(70.0, 100.0)
    assert lv["filter.av.rimin"] == "0.7000" and lv["filter.av.rimax"] == "1.0000" and lv["filter.av.romax"] == "1.0000"
    assert float(fx.glow_levels(70.0, 200.0)["filter.av.gimax"]) == pytest.approx(0.85)   # stretch ends sooner
    assert fx.glow_levels(70.0, 50.0)["filter.av.bomax"] == "0.5000"                      # dimmer pass
    assert fx.glow_levels(100.0, 100.0)["filter.av.rimin"] == "0.9900"                    # never an empty range
