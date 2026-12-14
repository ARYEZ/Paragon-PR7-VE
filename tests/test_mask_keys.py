"""Shape Mask keyframes (0.252.0, Fusion's animated masks): Center, size, angle and softness of a Shape Mask can be
keyed like any effect setting; the mask is drawn for every frame and moves with the keys. Real renders: a red clip
masked over grey."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, fx, keys, mlt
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


def masked(eng, tmp_path, keyed):
    p = Project(W, H)
    v2 = p.add_track("video").id
    clips = []
    for path, track in ((card(tmp_path, "grey.png", GREY), "v1"), (card(tmp_path, "red.png", RED), v2)):
        m = p.add_media(str(path), build.probe(eng, str(path)))
        clips.append(p.place(m.id, track, None, 0, 0, 30)[0])
    c = clips[1]
    c.props["fx"] = [{**fx.new("shape_mask"), "softness": 0.0, "width": 30.0, "height": 30.0}]
    for setting, ks in keyed.items():
        for f, v in ks:
            keys.put(c, keys.effect_name(0, setting), f, v)
    tl = build.Timeline(eng, p)

    def at(frame):
        pic = tl.producer.picture(frame, W, H)
        return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)
    return at


def near(px, colour, tol=16):
    return np.abs(px - np.array(colour)).max() <= tol


def test_mask_settings_can_be_keyed():
    for s in ("x", "y", "width", "height", "angle", "softness"):
        assert fx.animatable("shape_mask", s)
    assert not fx.animatable("shape_mask", "invert") and not fx.animatable("shape_mask", "shape")


def test_a_moving_mask(eng, tmp_path):
    at = masked(eng, tmp_path, {"x": [(0, -50.0), (29, 50.0)]})   # centre from a quarter in to three quarters
    first, mid, last = at(0), at(15), at(29)
    assert near(first[90, 80], RED) and near(first[90, 240], GREY)
    assert near(last[90, 240], RED) and near(last[90, 80], GREY)
    x = 160 + (-50 + 100 * 15 / 29) / 200 * W                      # where the keys put it at frame 15
    assert near(mid[90, int(x)], RED) and near(mid[90, 80], GREY) and near(mid[90, 240], GREY)


def test_a_growing_mask(eng, tmp_path):
    at = masked(eng, tmp_path, {"width": [(0, 10.0), (29, 90.0)], "height": [(0, 10.0), (29, 90.0)]})
    assert near(at(0)[90, 200], GREY) and near(at(29)[90, 200], RED)


def test_paused_keys_hold(eng, tmp_path):
    at = masked(eng, tmp_path, {"y": [(10, 40.0), (20, -40.0)]})  # before the first key: held at it
    assert near(at(0)[54, 160], RED) and near(at(0)[126, 160], GREY)
    assert near(at(29)[126, 160], RED) and near(at(29)[54, 160], GREY)
