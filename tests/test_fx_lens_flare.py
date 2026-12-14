"""Resolve's Lens Flare (0.201.0): a light's glow drawn by overlays.py and laid on by MLT's watermark, with ghosts on
the line from the light through the frame's centre; Position, Size and Brightness change what's drawn; Brightness 0
draws nothing."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, fx, overlays
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def black(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    path = tmp_path / "black.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("lens_flare"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def light(img, x, y):
    return img[y - 2:y + 3, x - 2:x + 3].mean()


def test_the_light_and_its_ghosts(eng, black):
    img = render(eng, black, x=-25.0, y=25.0, size=100.0, brightness=100.0)   # the light at (80, 45)
    assert light(img, 80, 45) > 200
    # the ghost at 1.1 of the way from the light through the centre (160, 90): (168, 94.5), pink
    gx, gy = 80 + 80 * 1.1, 45 + 45 * 1.1
    assert light(img, int(gx), int(gy)) > 20
    assert img[170, 10].mean() < 12                                           # a far corner stays dark
    # the family's colours: no blue or green cast anywhere
    lit = img[img.sum(axis=2) > 60]
    assert (lit[:, 2] <= lit[:, 0] + 2).all()


def test_position_moves_it(eng, black):
    img = render(eng, black, x=25.0, y=-25.0, size=100.0, brightness=100.0)   # the light at (240, 135)
    assert light(img, 240, 135) > 200 and light(img, 80, 45) < 60


def test_size_and_brightness(eng, black):
    small = render(eng, black, x=-25.0, y=25.0, size=40.0, brightness=100.0)
    big = render(eng, black, x=-25.0, y=25.0, size=200.0, brightness=100.0)
    assert light(big, 110, 45) > light(small, 110, 45) + 30                    # 30 px off the light: the glow reaches
    dim = render(eng, black, x=-25.0, y=25.0, size=100.0, brightness=40.0)
    bright = render(eng, black, x=-25.0, y=25.0, size=100.0, brightness=100.0)
    assert light(dim, 80, 45) < light(bright, 80, 45) - 60


def test_brightness_zero_draws_nothing(eng, black):
    img = render(eng, black, brightness=0.0)
    assert img.max() < 8


def test_the_picture_is_cached_by_content():
    e = fx.new("lens_flare")
    a = overlays.file({**e, "kind": "lens_flare"}, W, H, 1.0)
    assert a == overlays.file({**e, "kind": "lens_flare"}, W, H, 1.0)
    assert a != overlays.file({**e, "kind": "lens_flare", "size": 50.0}, W, H, 1.0)
