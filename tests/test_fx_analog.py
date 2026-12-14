"""Analog Damage (0.199.0): sideways softness, red bleeding right, noise and scan lines through MLT, each measured
on a picture read back from the built timeline."""
from pr7ve import build, fx
from tests.test_fx import W, one, pics  # noqa: F401  (pics is a fixture)


def row(eng, p, y=90, x0=0, x1=W):
    pic = build.Timeline(eng, p).producer.picture(5)
    return [pic.pixel(x, y)[:3] for x in range(x0, x1)]


def spread(values):
    m = sum(values) / len(values)
    return (sum((v - m) ** 2 for v in values) / len(values)) ** 0.5


def test_red_bleeds_right_of_a_white_edge(eng, pics):
    p, _ = one(eng, pics["half"], "analog", noise=0, soften=0, lines=0, bleed=8)
    px = row(eng, p, x0=W // 2 - 2, x1=W // 2 + 12)
    r, g, b = px[6]                                     # just right of the edge: red is still there, blue isn't
    assert r > 150 and b < 60, px[6]


def test_softness_spreads_an_edge_sideways_only(eng, pics):
    p, _ = one(eng, pics["half"], "analog", noise=0, bleed=0, lines=0, soften=0)
    sharp = sum(1 for v in row(eng, p) if 30 < v[1] < 225)
    p, _ = one(eng, pics["half"], "analog", noise=0, bleed=0, lines=0, soften=12)
    soft = sum(1 for v in row(eng, p) if 30 < v[1] < 225)
    assert soft >= sharp + 6


def test_noise_and_scan_lines(eng, pics):
    p, _ = one(eng, pics["grey"], "analog", noise=0, bleed=0, soften=0, lines=0)
    flat = [v[1] for v in row(eng, p)]
    p, _ = one(eng, pics["grey"], "analog", noise=100, bleed=0, soften=0, lines=0)
    assert spread([v[1] for v in row(eng, p)]) > spread(flat) + 5
    p, _ = one(eng, pics["grey"], "analog", noise=0, bleed=0, soften=0, lines=100)
    pic = build.Timeline(eng, p).producer.picture(5)
    col = [pic.pixel(160, y)[1] for y in range(30, 60)]
    assert max(col) - min(col) > 25                     # dark rows between grey ones


def test_all_zero_adds_nothing(eng, pics):
    _, c = one(eng, pics["grey"], "analog", noise=0, bleed=0, soften=0, lines=0)
    assert fx.filters(c, 1.0) == []
