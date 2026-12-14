"""Resolve FX Mirrors (0.240.0): one side of the picture reflected onto the other across a line that turns with Angle
and moves with Position; a mark on the kept side appears at its mirror place. Real renders of a quartered card."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
TL, TR, BL, BR, MARK = (200, 30, 50), (230, 110, 30), (70, 60, 64), (246, 238, 234), (20, 16, 18)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def card(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    q = QPainter(img)
    q.fillRect(0, 0, 160, 90, QColor(*TL))
    q.fillRect(160, 0, 160, 90, QColor(*TR))
    q.fillRect(0, 90, 160, 90, QColor(*BL))
    q.fillRect(160, 90, 160, 90, QColor(*BR))
    q.fillRect(240, 30, 30, 30, QColor(*MARK))            # in the top-right quarter
    q.end()
    path = tmp_path / "card.png"
    assert img.save(str(path))
    return path


def render(eng, tmp_path, **params):
    path = card(tmp_path)
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("mirrors"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def near(px, colour, tol=14):
    return np.abs(px - np.array(colour)).max() <= tol


def test_the_right_side_reflected_onto_the_left(eng, tmp_path):
    img = render(eng, tmp_path, angle=0.0)
    assert near(img[20, 20], TR) and near(img[150, 20], BR)
    assert near(img[45, 65], MARK)                        # 320 - 255 = 65
    assert near(img[45, 255], MARK) and near(img[20, 300], TR)   # the kept side as it was


def test_angle_turns_the_line(eng, tmp_path):
    img = render(eng, tmp_path, angle=180.0)
    assert near(img[20, 300], TL) and near(img[150, 300], BL)
    img = render(eng, tmp_path, angle=90.0)               # pointing up: the top half kept, reflected below
    assert near(img[170, 20], TL) and near(img[170, 300], TR)
    assert near(img[135, 255], MARK)                       # 180 - 45 = 135


def test_position_moves_the_line(eng, tmp_path):
    img = render(eng, tmp_path, angle=0.0, x=25.0)        # the line at x = 240
    assert near(img[45, 220], MARK)                        # 255 reflected about 240 = 225
    assert near(img[150, 100], BR)


def test_the_rule_and_the_tile():
    e = {**fx.new("mirrors"), "angle": 0.0}
    assert fx.mirrors_point(e, 320, 180, 300, 10) == (300, 10)
    assert fx.mirrors_point(e, 320, 180, 20, 10) == (300, 10)
    assert effects.preview("fx.mirrors") is not None
