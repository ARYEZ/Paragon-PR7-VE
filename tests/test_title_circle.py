"""Fusion's Text+ Circle layout (0.256.0): a title's letters set round a circle, the line centred on the angle,
each letter upright on the circle; Write On still counts letters there. Read from the drawn picture."""
import math

import numpy as np

from pr7ve import effects, titles
from pr7ve.project import TITLE, TITLE_KINDS

W, H = 640, 360


def look(**values):
    return {**TITLE, "text": "OOOOOOOOOOOO", "size": 40.0, "shadow": 0.0, "circle": 120.0, **values}


def alpha(img):
    a = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.width(), 4)[..., 3]
    return a.astype(int)


def test_letters_sit_on_the_circle(qapp):
    a = alpha(titles.render(look(), W, H, W, H))
    ys, xs = np.nonzero(a > 128)
    assert len(xs) > 200
    r = np.hypot(xs - W / 2, ys - H / 2)
    k = H / H
    assert r.min() > 120 * k - 4 and r.max() < 120 * k + 40 * k     # on the circle, outward from it
    assert ys.mean() < H / 2 - 40                                     # centred on the top (90 degrees)
    left, right = xs[xs < W / 2], xs[xs >= W / 2]
    assert abs(len(left) - len(right)) < 0.15 * len(xs)             # symmetric about the top


def test_angle_moves_the_line_round(qapp):
    a = alpha(titles.render(look(circle_angle=-90.0), W, H, W, H))
    ys, xs = np.nonzero(a > 128)
    assert ys.mean() > H / 2 + 40                                     # at the bottom
    a = alpha(titles.render(look(circle_angle=0.0), W, H, W, H))
    ys, xs = np.nonzero(a > 128)
    assert xs.mean() > W / 2 + 40                                     # on the right


def test_place_turns_letters_upright():
    x, y, turn = titles.circle_place(100.0, 90.0, 0.0)
    assert abs(x) < 1e-9 and abs(y + 100) < 1e-9 and abs(turn) < 1e-9
    x, y, turn = titles.circle_place(100.0, 90.0, 100 * math.pi / 2)  # a quarter round: clockwise to the right
    assert abs(x - 100) < 1e-6 and abs(y) < 1e-6 and abs(turn - 90) < 1e-6


def test_write_on_and_off(qapp):
    full = alpha(titles.render(look(), W, H, W, H))
    some = alpha(titles.render(dict(look(), chars=3), W, H, W, H))
    assert 0 < (some > 128).sum() < 0.4 * (full > 128).sum()
    flat = alpha(titles.render(look(circle=0.0), W, H, W, H))
    ys, xs = np.nonzero(flat > 128)
    assert ys.max() - ys.min() < 60                                   # one straight line


def test_in_the_library():
    assert "circle_title" in effects.TABS["TITLES"] and TITLE_KINDS["circle_title"]["circle"] > 0
