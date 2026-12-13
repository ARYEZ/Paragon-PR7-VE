"""Directional Blur and Chromatic Aberration (0.116.0): FFmpeg's dblur and rgbashift through
MLT, each checked on a real picture read back from the built timeline."""

from PySide6.QtGui import QColor

from pr7ve import build, fx
from tests.test_fx import H, W, one, picture, pics  # noqa: F401  (pics is a fixture)


def frame(eng, p):
    return build.Timeline(eng, p).producer.picture(5)


def dot(path):
    return picture(path, lambda q: q.fillRect(W // 2 - 4, H // 2 - 4, 8, 8, QColor("#FFFFFF")))


def lit(pic, xs, ys, level=24):
    return [(x, y) for y in ys for x in xs if max(pic.pixel(x, y)[:3]) > level]


def test_directional_blur_smears_along_its_angle(eng, tmp_path):
    path = dot(tmp_path / "dot.png")
    p, _ = one(eng, path)
    sharp = frame(eng, p)
    assert not lit(sharp, [W // 2 + 15], [H // 2])
    p, _ = one(eng, path, "directional", length=40, angle=0)           # sideways
    f = frame(eng, p)
    assert lit(f, [W // 2 + 15, W // 2 - 15], [H // 2], 8)            # light both sides along the row
    assert not lit(f, [W // 2], [H // 2 + 20, H // 2 - 20], 8)        # nothing above or below
    p, _ = one(eng, path, "directional", length=40, angle=90)          # up and down
    f = frame(eng, p)
    assert lit(f, [W // 2], [H // 2 + 15, H // 2 - 15], 8)
    assert not lit(f, [W // 2 + 20, W // 2 - 20], [H // 2], 8)
    _p, c = one(eng, path, "directional", length=0)
    assert fx.filters(c, 1.0) == []


def test_chromatic_aberration_pulls_red_and_blue_apart(eng, pics):
    p, _ = one(eng, pics["half"])
    x = W // 2 + 4                                                      # just right of the white half
    assert max(frame(eng, p).pixel(x, 90)[:3]) < 40
    p, _ = one(eng, pics["half"], "aberration", amount=10)
    r, g, b = frame(eng, p).pixel(x, 90)[:3]
    assert r > 150 and g < 60 and b < 60                                # red pulled right past the edge
    r, g, b = frame(eng, p).pixel(W // 2 - 5, 90)[:3]
    assert r > 150 and g > 150 and b < 60                               # blue's edge pulled left first
    _p, c = one(eng, pics["half"], "aberration", amount=0)
    assert fx.filters(c, 1.0) == []


def test_sizes_follow_the_engine(eng, pics):
    _p, c = one(eng, pics["half"], "aberration", amount=10)
    assert fx.filters(c, 0.5) == [("avfilter.rgbashift", {"av.rh": 5, "av.bh": -5, "av.edge": "smear"})]
    _p, c = one(eng, pics["half"], "directional", length=20, angle=-90)
    (svc, props), = fx.filters(c, 0.5)
    assert svc == "avfilter.dblur" and props["av.radius"] == "10.00" and props["av.angle"] == "270"
