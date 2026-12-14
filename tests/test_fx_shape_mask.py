"""Shape Mask (0.248.0, Fusion's Ellipse / Rectangle mask on a clip): the clip is kept inside an ellipse or a
rectangle and see-through elsewhere, so the track below shows round it. Real renders."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
RED, GREY = (222, 6, 57), (70, 60, 64)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def card(tmp_path, name, colour):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*colour))
    path = tmp_path / name
    assert img.save(str(path))
    return path


def masked(eng, tmp_path, **params):
    p = Project(W, H)
    v2 = p.add_track("video").id
    for path, track, extra in ((card(tmp_path, "grey.png", GREY), "v1", None),
                               (card(tmp_path, "red.png", RED), v2, params)):
        m = p.add_media(str(path), build.probe(eng, str(path)))
        c = p.place(m.id, track, None, 0, 0, 24)[0]
        if extra is not None:
            c.props["fx"] = [{**fx.new("shape_mask"), "softness": 0.0, **extra}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def near(px, colour, tol=16):
    return np.abs(px - np.array(colour)).max() <= tol


def test_ellipse_keeps_its_inside(eng, tmp_path):
    img = masked(eng, tmp_path)                       # a circle 60 % of the height across, in the middle
    assert near(img[90, 160], RED) and near(img[90, 205], RED) and near(img[50, 160], RED)
    assert near(img[90, 225], GREY) and near(img[10, 160], GREY)
    assert near(img[45, 205], GREY)                   # the circle's box corner is outside it


def test_rectangle_and_invert(eng, tmp_path):
    rect = masked(eng, tmp_path, shape=1.0)
    assert near(rect[45, 205], RED) and near(rect[90, 225], GREY)
    inv = masked(eng, tmp_path, shape=1.0, invert=1.0)
    assert near(inv[90, 160], GREY) and near(inv[10, 10], RED)


def test_position_and_angle(eng, tmp_path):
    moved = masked(eng, tmp_path, x=50.0, y=50.0, width=30.0, height=30.0)   # right and up
    assert near(moved[45, 240], RED) and near(moved[90, 160], GREY)
    bar = masked(eng, tmp_path, shape=1.0, width=100.0, height=20.0)
    assert near(bar[90, 230], RED) and near(bar[30, 160], GREY)
    turned = masked(eng, tmp_path, shape=1.0, width=100.0, height=20.0, angle=90.0)
    assert near(turned[30, 160], RED) and near(turned[90, 230], GREY)


def test_softness_fades_the_edge(eng, tmp_path):
    hard = masked(eng, tmp_path)
    soft = masked(eng, tmp_path, softness=40.0)
    edge = soft[90, 214]                              # the circle's rim, 54 px right of the middle
    assert not near(edge, RED) and not near(edge, GREY)
    assert near(hard[90, 200], RED)


def test_window_maths_and_tile():
    w = fx.mask_window({**fx.new("shape_mask"), "x": 50.0, "y": -50.0, "width": 90.0, "angle": 30.0}, 16 / 9)
    assert w["shape"] == "circle" and w["x"] == 0.75 and w["y"] == 0.75 and w["angle"] == -30.0
    assert abs(w["w"] - 0.9 / (16 / 9)) < 1e-9 and w["h"] == 0.6
    assert effects.preview("fx.shape_mask") is not None


def test_angle_turns_anticlockwise(eng, tmp_path):
    bar = masked(eng, tmp_path, shape=1.0, width=100.0, height=10.0, angle=45.0)
    assert near(bar[50, 200], RED) and near(bar[130, 120], RED)      # up and to the right, as Resolve's rotation
    assert near(bar[50, 120], GREY) and near(bar[130, 200], GREY)
