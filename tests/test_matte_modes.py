"""Matte composite modes (0.251.0, Resolve's Alpha / Inverted Alpha / Lum / Inverted Lum): the clip set to one isn't
seen; it cuts the picture below, which shows where the matte is white (or, inverted, black) and is black elsewhere.
Real renders: an orange picture under a matte that is white / opaque on its left half only."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, mlt
from pr7ve.project import COMPOSITE_MODES, MATTE_MODES, Project

W, H = 320, 180
ORANGE = (255, 128, 64)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def picture(path, fill, left=None, alpha=False):
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(QColor(*fill) if not alpha else QColor(0, 0, 0, 0))
    if left is not None:
        p = QPainter(img)
        p.fillRect(0, 0, W // 2, H, QColor(*left))
        p.end()
    assert img.save(str(path))
    return path


def stack(eng, tmp_path, mode, matte):
    p = Project(W, H)
    low = picture(tmp_path / "orange.png", ORANGE)
    m1 = p.add_media(str(low), build.probe(eng, str(low))).id
    m2 = p.add_media(str(matte), build.probe(eng, str(matte))).id
    p.place(m1, "v1", None, 0, 0, 30)
    v2 = p.add_track("video")
    c = p.place(m2, v2.id, None, 0, 0, 30)[0]
    c.props["composite"] = mode
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def near(px, colour, tol=12):
    return np.abs(px - np.array(colour)).max() <= tol


def test_the_modes_are_offered():
    assert set(MATTE_MODES) <= set(COMPOSITE_MODES)
    assert [COMPOSITE_MODES[m] for m in MATTE_MODES] == ["Alpha", "Inverted Alpha", "Lum", "Inverted Lum"]


@pytest.mark.parametrize("mode,left,right", [("lum", ORANGE, (0, 0, 0)), ("inv_lum", (0, 0, 0), ORANGE)])
def test_lum(eng, tmp_path, mode, left, right):
    matte = picture(tmp_path / "bw.png", (0, 0, 0), left=(255, 255, 255))      # white left, black right, opaque
    img = stack(eng, tmp_path, mode, matte)
    assert near(img[90, 60], left) and near(img[90, 260], right)


def test_lum_is_a_level_not_a_switch(eng, tmp_path):
    matte = picture(tmp_path / "grey.png", (128, 128, 128))
    img = stack(eng, tmp_path, "lum", matte)
    assert near(img[90, 160], tuple(v * 128 / 255 for v in ORANGE), tol=14)


@pytest.mark.parametrize("mode,left,right", [("alpha", ORANGE, (0, 0, 0)), ("inv_alpha", (0, 0, 0), ORANGE)])
def test_alpha(eng, tmp_path, mode, left, right):
    matte = picture(tmp_path / "cut.png", (0, 0, 0), left=(40, 40, 40), alpha=True)   # dark but opaque left half
    img = stack(eng, tmp_path, mode, matte)
    assert near(img[90, 60], left) and near(img[90, 260], right)


def test_normal_still_shows_the_clip(eng, tmp_path):
    matte = picture(tmp_path / "bw.png", (0, 0, 0), left=(255, 255, 255))
    img = stack(eng, tmp_path, "normal", matte)
    assert near(img[90, 60], (255, 255, 255)) and near(img[90, 260], (0, 0, 0))
