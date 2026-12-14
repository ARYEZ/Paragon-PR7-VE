"""Resolve's Light Rays (0.190.0): light streams outwards from the bright parts, away from the centre; the area on
the centre's side of a light stays as it was, the dark parts stay dark, and Length 0 / Brightness 0 change nothing."""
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
    """Onyx with a white square right of the middle (the rays' centre is the middle)."""
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(20, 20, 20))
    q = QPainter(img)
    q.fillRect(200, 80, 20, 20, QColor(255, 255, 255))
    q.end()
    path = tmp_path / "lamp.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("light_rays"), **params}]
    pic = build.Timeline(eng, p).producer.picture(0)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def test_rays_stream_away_from_the_centre(eng, lamp):
    plain = render(eng, lamp)
    lit = render(eng, lamp, threshold=70.0, length=60.0, brightness=300.0)
    assert lit[90, 250].mean() > plain[90, 250].mean() + 15     # beyond the square, away from the centre: a ray
    assert abs(lit[90, 170].mean() - plain[90, 170].mean()) <= 3  # between the centre and the square: as it was
    assert abs(lit[20, 20].mean() - plain[20, 20].mean()) <= 3    # far off the ray: as it was
    assert lit[90, 210].mean() >= 250                             # the square stays white


def test_length_and_brightness(eng, lamp):
    plain = render(eng, lamp)
    short = render(eng, lamp, length=20.0, brightness=300.0)
    long = render(eng, lamp, length=80.0, brightness=300.0)
    assert long[90, 290].mean() > short[90, 290].mean() + 5      # a longer ray reaches further out
    dim = render(eng, lamp, length=60.0, brightness=100.0)
    bright = render(eng, lamp, length=60.0, brightness=300.0)
    assert bright[90, 250].mean() > dim[90, 250].mean() + 5
    for off in (render(eng, lamp, length=0.0), render(eng, lamp, brightness=0.0)):
        assert np.abs(off - plain).max() <= 2


def test_the_filters():
    e = {**fx.new("light_rays")}
    services = [s for s, _ in fx.light_rays(e)]
    assert services == ["mask_start", "avfilter.geq", "avfilter.colorlevels", "mask_apply"]
    assert fx.light_rays({**e, "length": 0.0}) == []
