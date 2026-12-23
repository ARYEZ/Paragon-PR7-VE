"""Resolve FX Warper (0.404.0): pins that pull the picture. Real renders of a ramp against the rule in Python
(`fx.warper_point`)."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 160, 90


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture(scope="module")
def ramp(tmp_path_factory):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    for y in range(H):
        for x in range(W):
            img.setPixelColor(x, y, QColor(int(x * 255 / (W - 1)), int(y * 255 / (H - 1)), 128))
    path = tmp_path_factory.mktemp("warp") / "ramp.png"
    assert img.save(str(path))
    return str(path)


def render(eng, ramp, **params):
    p = Project(W, H)
    m = p.add_media(ramp, build.probe(eng, ramp))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    c.props["fx"] = [{**fx.new("warper"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def test_matches_the_rule(eng, ramp):
    e = {**fx.new("warper"), "dx2": 12.0, "dy2": 8.0, "dx1": -6.0, "reach": 30.0}
    got = render(eng, ramp, **e)
    good = total = 0
    for y in range(4, H - 4, 3):
        for x in range(4, W - 4, 3):
            sx, sy = fx.warper_point(e, W, H, x, y)
            if not (2 <= sx <= W - 3 and 2 <= sy <= H - 3):
                continue
            want = (sx * 255 / (W - 1), sy * 255 / (H - 1))
            total += 1
            good += abs(got[y, x, 0] - want[0]) <= 8 and abs(got[y, x, 1] - want[1]) <= 8
    assert total > 300 and good / total > 0.95, (good, total)


def test_pin_moves_its_point_and_far_stays(eng, ramp):
    plain = render(eng, ramp)
    moved = render(eng, ramp, dx2=10.0, reach=15.0)          # the middle pin moves 10 % of the width right
    tx = W // 2 + 16
    assert abs(moved[45, tx, 0] - plain[45, W // 2, 0]) <= 8  # what was in the middle is now there
    assert np.abs(moved[5, 5] - plain[5, 5]).max() <= 3      # a corner far off is untouched


def test_left_out_and_tile():
    assert fx.warper(fx.new("warper")) == []
    assert "fx.warper" in effects.FX_KINDS
