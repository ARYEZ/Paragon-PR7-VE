"""Scanlines (0.155.0): FFmpeg's drawgrid through MLT, dark rows at the spacing, read back on a white picture."""
from pr7ve import fx
from tests.test_fx import lum, one, pics, px  # noqa: F401  (pics is a fixture)


def test_args():
    e = fx.new("scanlines")
    assert fx.scanlines(e) == {"av.x": 0, "av.y": 0, "av.w": 0, "av.h": 6, "av.t": 2, "av.color": "black@0.600"}
    assert fx.scanlines(dict(e, strength=0)) is None
    assert fx.scanlines(dict(e, spacing=4, thickness=9))["av.t"] == 3          # always some picture between
    assert fx.scanlines(e, scale=2)["av.h"] == 12


def test_rows_go_dark(eng, pics):
    p, _c = one(eng, pics["white"], "scanlines", spacing=10, thickness=2, strength=100)
    assert lum(px(eng, p, 100, 0)) < 30 and lum(px(eng, p, 100, 11)) < 30      # each line two rows high
    assert lum(px(eng, p, 100, 5)) > 230 and lum(px(eng, p, 100, 15)) > 230    # the rest untouched
    p, _c = one(eng, pics["white"], "scanlines", spacing=10, thickness=2, strength=50)
    assert 90 < lum(px(eng, p, 100, 10)) < 170                                  # half see-through
