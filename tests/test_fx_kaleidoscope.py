"""Kaleidoscope (0.210.0): FFmpeg's geq through MLT, read back on a picture that is white left of x = 160 and black
right of it, and compared pixel by pixel with `fx.kaleidoscope_angle` (the one rule both use)."""
import math

from pr7ve import build, fx
from tests.test_fx import W, H, lum, one, pics  # noqa: F401  (pics is a fixture)


def white(eng, p, n=5):
    pic = build.Timeline(eng, p).producer.picture(n)
    return [[lum(pic.pixel(x, y)[:3]) > 128 for x in range(W)] for y in range(H)]


def expected(segments, angle, cx=0.0, cy=0.0):
    """White where the read-from point lies left of the edge (centre in shares of the frame from the middle)."""
    ox, oy = W / 2 + cx * W, H / 2 - cy * H
    out = []
    for y in range(H):
        row = []
        for x in range(W):
            u, v = x + 0.5 - ox, y + 0.5 - oy
            a = fx.kaleidoscope_angle(math.atan2(v, u), segments, math.radians(angle))
            row.append(ox + math.hypot(u, v) * math.cos(a) < W / 2)
        out.append(row)
    return out


def agree(a, b):
    return sum(p == q for ra, rb in zip(a, b) for p, q in zip(ra, rb)) / (W * H)


def test_the_fold():
    seg = 2 * math.pi / 6
    for theta in (0.1, 0.9, 2.0, -1.3, 5.5):
        a = fx.kaleidoscope_angle(theta, 6, 0.0)
        assert 0 <= a <= seg / 2 + 1e-9
        assert math.isclose(math.cos(6 * a), math.cos(6 * theta), abs_tol=1e-9)    # mirrored, not moved
    assert fx.warp_expr(fx.new("kaleidoscope")).startswith("st(0,")
    assert fx.filters(type("C", (), {"props": {"fx": [fx.new("kaleidoscope")]}})(), 1.0)[0][0] == "avfilter.geq"


def test_two_segments_show_one_half_mirrored(eng, pics):
    p, _c = one(eng, pics["half"], "kaleidoscope", segments=2, angle=0)      # reads the lower right: black
    got = white(eng, p)
    assert sum(map(sum, got)) < W * H * 0.03
    p, _c = one(eng, pics["half"], "kaleidoscope", segments=2, angle=90)     # reads the lower left: white
    got = white(eng, p)
    assert sum(map(sum, got)) > W * H * 0.97


def test_matches_the_rule(eng, pics):
    for seg, ang, cx, cy in ((6, 75, 0, 0), (4, 60, 0, 0), (8, 0, -0.1, 0.1)):   # wedges across the edge
        p, _c = one(eng, pics["half"], "kaleidoscope", segments=seg, angle=ang, x=cx * 100, y=cy * 100)
        got = white(eng, p)
        assert agree(got, expected(seg, ang, cx, cy)) > 0.97, (seg, ang, cx, cy)
        assert 0.03 < sum(map(sum, got)) / (W * H) < 0.97                  # both colours shown
