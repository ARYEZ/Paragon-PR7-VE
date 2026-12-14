"""Waviness / Ripples (0.185.0): FFmpeg's geq through MLT, read back on a picture with a straight upright edge."""
from pr7ve import build, fx
from tests.test_fx import W, H, lum, one, pics  # noqa: F401  (pics is a fixture)


def edge(eng, p, y, n=5):
    """Where the white half ends on row y (the picture is white left of x = 160)."""
    pic = build.Timeline(eng, p).producer.picture(n)
    xs = [x for x in range(W) if lum(pic.pixel(x, y)[:3]) > 128]
    return max(xs) if xs else None


def test_expressions():
    assert fx.warp_expr(dict(fx.new("waviness"), amount=0)) is None
    assert fx.warp_expr(dict(fx.new("ripples"), amount=0)) is None
    assert "T" in fx.warp_expr(fx.new("waviness")) and "hypot" in fx.warp_expr(fx.new("ripples"))
    assert fx.filters(type("C", (), {"props": {"fx": [fx.new("waviness")]}})(), 1.0)[0][0] == "avfilter.geq"


def test_waviness_bends_an_upright_edge(eng, pics):
    p, _c = one(eng, pics["half"])
    assert {edge(eng, p, y) for y in range(0, H, 9)} == {W // 2 - 1}           # straight without it
    p, _c = one(eng, pics["half"], "waviness", amount=50, wavelength=50, speed=0)
    xs = [edge(eng, p, y) for y in range(H)]
    move = 0.5 * fx.WAVE_MOVE * W                                             # 12.8 px
    assert max(xs) - (W // 2 - 1) > move * 0.8 and (W // 2 - 1) - min(xs) > move * 0.8
    assert max(xs) - min(xs) < 2 * move + 4
    assert abs(xs[0] - xs[90]) < 3                                           # wavelength = half the height


def test_waviness_at_ninety_degrees_leaves_the_upright_edge_alone(eng, pics):
    p, _c = one(eng, pics["half"], "waviness", amount=80, wavelength=30, speed=0, angle=90)
    xs = {edge(eng, p, y) for y in range(0, H, 7)}
    assert max(xs) - min(xs) <= 1


def test_waviness_moves_with_time(eng, pics):
    p, _c = one(eng, pics["half"], "waviness", amount=50, wavelength=50, speed=2)
    assert [edge(eng, p, y, 2) for y in range(0, H, 10)] != [edge(eng, p, y, 8) for y in range(0, H, 10)]


def test_ripples_ring_out_from_the_centre(eng, pics):
    p, _c = one(eng, pics["half"], "ripples", amount=80, wavelength=20, speed=0)
    xs = [edge(eng, p, y) for y in range(0, H, 6)]
    assert max(xs) - min(xs) <= 1           # centred on the edge: each of its points is pushed along the edge itself
    p, _c = one(eng, pics["half"], "ripples", amount=80, wavelength=20, speed=0, x=-25)   # the centre at x = 80
    xs = [edge(eng, p, y) for y in range(H)]
    assert max(xs) - min(xs) > 4                                              # now the rings bend it
    assert all(abs(xs[H // 2 - d] - xs[H // 2 + d]) <= 1 for d in range(5, 80, 7))   # mirrored about the centre


def test_vortex_twists_inside_its_circle_only(eng, pics):
    p, _c = one(eng, pics["half"], "vortex", angle=90, size=30)       # radius 54 px about (160, 90)
    assert edge(eng, p, 5) == W // 2 - 1 and edge(eng, p, H - 5) == W // 2 - 1    # outside: untouched
    near = [edge(eng, p, y) for y in range(H // 2 - 30, H // 2 + 30, 4)]
    assert max(near) - min(near) > 10                                  # the edge curls around the centre
    assert fx.warp_expr(dict(fx.new("vortex"), angle=0)) is None


def test_dent_bulges_and_pinches(eng, pics):
    base = W // 2 - 1
    p, _c = one(eng, pics["half"], "dent", amount=100, size=40, x=-10)   # centre 32 px left of the edge
    out = edge(eng, p, H // 2)
    assert out > base + 4                                              # magnified: the edge pushed away from the centre
    assert edge(eng, p, 2) == base                                     # outside the circle (radius 72 px)
    p, _c = one(eng, pics["half"], "dent", amount=-100, size=40, x=-10)
    assert edge(eng, p, H // 2) < base - 4                             # pinched: pulled towards it
    assert fx.warp_expr(dict(fx.new("dent"), amount=0)) is None


def soft(eng, p, y, n=5):
    """How many pixels on row y are part way between black and white (0 or 1 for a sharp edge)."""
    pic = build.Timeline(eng, p).producer.picture(n)
    return sum(1 for x in range(W) if 40 < lum(pic.pixel(x, y)[:3]) < 215)


def test_zoom_blur_streaks_along_rays(eng, pics):
    p, _c = one(eng, pics["half"])
    assert soft(eng, p, H // 2) <= 1
    p, _c = one(eng, pics["half"], "zoom_blur", amount=80, x=-25)     # centre at x = 80: row 90 is a ray across the edge
    assert soft(eng, p, H // 2) > 12
    assert fx.warp_expr(dict(fx.new("zoom_blur"), amount=0)) is None


def test_radial_blur_grows_away_from_its_centre(eng, pics):
    p, _c = one(eng, pics["half"], "radial_blur", angle=15)          # centred on the edge
    assert soft(eng, p, H // 2) <= 2                                  # at the centre nothing turns
    assert soft(eng, p, 5) > 8                                        # 85 px out, the arcs cross the edge
    assert fx.warp_expr(dict(fx.new("radial_blur"), angle=0)) is None
