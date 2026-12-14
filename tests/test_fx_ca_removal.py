"""Resolve FX Chromatic Aberration Removal (0.236.0): a lens that draws red larger and blue smaller than green leaves
coloured fringes towards the corners; scaling red and blue back about the middle puts them on green again. Real
renders of a picture made with exactly that fault."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
RED_SCALE, BLUE_SCALE = 1.03, 0.97      # the fault: red drawn 3 % larger, blue 3 % smaller than green


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def faulty(tmp_path):
    """White bars on dark grey; each channel drawn at its own scale about the middle."""
    def plane(scale):
        y, x = np.mgrid[0:H, 0:W]
        sx = W / 2 + (x + 0.5 - W / 2) / scale
        return np.where(((sx // 16) % 2 == 1), 230, 30).astype(np.uint8)
    rgb = np.dstack([plane(RED_SCALE), plane(1.0), plane(BLUE_SCALE)])
    img = QImage(W, H, QImage.Format.Format_RGB32)
    for yy in range(H):
        for xx in range(W):
            r, g, b = rgb[yy, xx]
            img.setPixelColor(xx, yy, QColor(int(r), int(g), int(b)))
    path = tmp_path / "faulty.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("ca_removal"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def fringe(img):
    """How far red and blue stray from green, near the sides (where the fault shows most)."""
    side = np.r_[0:60, W - 60:W]
    part = img[40:140][:, side]
    return np.abs(part[..., 0] - part[..., 1]).mean(), np.abs(part[..., 2] - part[..., 1]).mean()


def test_red_and_blue_are_put_back_on_green(eng, tmp_path):
    path = faulty(tmp_path)
    red0, blue0 = fringe(render(eng, path))
    assert red0 > 25 and blue0 > 25                                   # the fault shows
    red1, blue1 = fringe(render(eng, path, red=3.0, blue=-3.0))
    assert red1 < red0 * 0.25 and blue1 < blue0 * 0.25, (red0, blue0, red1, blue1)


def test_each_channel_on_its_own_and_the_wrong_way(eng, tmp_path):
    path = faulty(tmp_path)
    red0, blue0 = fringe(render(eng, path))
    red1, blue1 = fringe(render(eng, path, red=3.0, blue=0.0))
    assert red1 < red0 * 0.25 and abs(blue1 - blue0) < 3              # blue left alone
    red2, _ = fringe(render(eng, path, red=-3.0, blue=0.0))
    assert red2 > red0                                                # the wrong way makes it worse


def test_zero_does_nothing_and_the_middle_stays(eng, tmp_path):
    path = faulty(tmp_path)
    assert fx.ca_removal({**fx.new("ca_removal"), "red": 0.0, "blue": 0.0}) == []
    plain, fixed = render(eng, path), render(eng, path, red=3.0, blue=-3.0)
    assert np.abs(fixed[85:95, 150:170, 1] - plain[85:95, 150:170, 1]).max() <= 2   # green untouched


def test_tile():
    assert effects.preview("fx.ca_removal") is not None
