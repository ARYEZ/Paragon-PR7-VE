"""Gamut Limiter (0.198.0): FFmpeg's lutyuv through MLT holds white under White %, black over Black % and colour
under Saturation %; checked on pictures read back from the built timeline."""
from pr7ve import fx
from tests.test_fx import one, pics, px  # noqa: F401  (pics is a fixture)


def test_white_is_held_under_the_limit(eng, pics):
    p, _ = one(eng, pics["white"])
    assert min(px(eng, p, 160, 90)) > 245
    p, _ = one(eng, pics["white"], "gamut_limit", high=80)
    held = px(eng, p, 160, 90)
    assert all(abs(v - 204) <= 8 for v in held), held           # 80 % of the range: grey 204


def test_black_is_lifted_over_the_limit(eng, pics):
    p, _ = one(eng, pics["half"], "gamut_limit", low=20)
    lifted = px(eng, p, 300, 90)                                  # the black half
    assert all(abs(v - 51) <= 8 for v in lifted), lifted


def test_colour_is_held_under_the_saturation_limit(eng, pics):
    p, _ = one(eng, pics["green"])
    r0, g0, b0 = px(eng, p, 160, 90)
    p, _ = one(eng, pics["green"], "gamut_limit", saturation=30)
    r, g, b = px(eng, p, 160, 90)
    assert g0 - max(r0, b0) > 200 and 20 < g - max(r, b) < g0 - max(r0, b0) - 80


def test_untouched_limits_add_nothing(eng, pics):
    _, c = one(eng, pics["white"], "gamut_limit")
    assert fx.filters(c, 1.0) == []
