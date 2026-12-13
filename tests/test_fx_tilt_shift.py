"""Resolve's Tilt-Shift Blur (0.140.0): the focus band stays sharp, the top and bottom of the picture are blurred,
Position moves the band and Blur 0 changes nothing."""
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
def stripes(tmp_path):
    """Upright black and white stripes, 8 px wide, over the whole frame: blur shows as lost contrast along a row."""
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(255, 255, 255))
    q = QPainter(img)
    for x in range(0, W, 16):
        q.fillRect(x, 0, 8, H, QColor(0, 0, 0))
    q.end()
    path = tmp_path / "stripes.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("tilt_shift"), **params}]
    pic = build.Timeline(eng, p).producer.picture(0)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].mean(axis=2)


def contrast(a, row):
    return float(a[row, 40:280].max() - a[row, 40:280].min())


def test_band_sharp_and_the_rest_blurred(eng, stripes):
    plain = render(eng, stripes)
    a = render(eng, stripes, blur=60.0, position=50.0, size=30.0, softness=10.0)
    assert contrast(a, 90) > contrast(plain, 90) * 0.9           # the middle of the band: still sharp
    assert contrast(a, 10) < contrast(plain, 10) * 0.3           # the top: blurred
    assert contrast(a, 170) < contrast(plain, 170) * 0.3         # the bottom: blurred
    hard = render(eng, stripes, blur=60.0, size=30.0, softness=0.0)
    soft = render(eng, stripes, blur=60.0, size=30.0, softness=40.0)
    assert contrast(hard, 50) < 10 and contrast(soft, 50) > 20    # Softness fades the sharpness out past the band


def test_position_moves_the_band(eng, stripes):
    plain = render(eng, stripes)
    a = render(eng, stripes, blur=60.0, position=20.0, size=20.0, softness=5.0)
    assert contrast(a, 36) > contrast(plain, 36) * 0.9           # the band is now near the top
    assert contrast(a, 140) < contrast(plain, 140) * 0.3


def test_blur_zero_changes_nothing(eng, stripes):
    plain = render(eng, stripes)
    assert np.abs(render(eng, stripes, blur=0.0) - plain).max() <= 1
    assert fx.filters(type("C", (), {"props": {"fx": [{**fx.new("tilt_shift"), "blur": 0.0}]}, "get": lambda s, k, d=None: s.props.get(k, d)})()) == []


def test_the_band_window():
    w = fx.tilt_window({**fx.new("tilt_shift"), "position": 25.0, "size": 40.0, "softness": 20.0, "angle": 10.0})
    assert w["shape"] == "linear" and w["invert"] and w["y"] == 0.25 and w["h"] == 0.4 and w["angle"] == 10.0
    assert w["soft"] == pytest.approx(0.1)
