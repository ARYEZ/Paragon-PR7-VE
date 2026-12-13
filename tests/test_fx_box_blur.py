"""Box Blur (0.153.0): FFmpeg's avgblur through MLT, Strength / Iterations / Horizontal-Vertical ratio, read back."""
from pr7ve import fx
from tests.test_fx import lum, one, pics, px  # noqa: F401  (pics is a fixture)
from tests.test_fx_lens import dot, frame, lit


def test_passes():
    e = fx.new("box_blur")
    assert fx.box_blur(e) == [{"av.sizeX": 10, "av.sizeY": 10}] * 2
    assert fx.box_blur(dict(e, ratio=100, iterations=3)) == [{"av.sizeX": 10, "av.sizeY": 1}] * 3
    assert fx.box_blur(dict(e, ratio=-50)) == [{"av.sizeX": 5, "av.sizeY": 10}] * 2
    assert fx.box_blur(dict(e, strength=0)) == []
    assert fx.box_blur(dict(e, strength=10), scale=2) == [{"av.sizeX": 20, "av.sizeY": 20}] * 2


def test_it_softens_the_edge_and_follows_the_ratio(eng, pics, tmp_path):
    p, _c = one(eng, pics["half"], "box_blur", strength=20)              # white | black at x = 160
    assert 40 < lum(px(eng, p, 156, 90)) < 245 and 10 < lum(px(eng, p, 164, 90)) < 215
    assert lum(px(eng, p, 20, 90)) > 240 and lum(px(eng, p, 300, 90)) < 15
    p, _c = one(eng, pics["half"], "box_blur", strength=20, ratio=-100)  # down only: the upright edge stays sharp
    assert lum(px(eng, p, 154, 90)) > 235 and lum(px(eng, p, 166, 90)) < 20
    path = dot(tmp_path / "dot.png")                                      # an 8 x 8 white dot in the middle
    p, _c = one(eng, path, "box_blur", strength=20, ratio=100)            # across only: smeared sideways
    pic = frame(eng, p)
    across = lit(pic, range(130, 190, 2), [90], 8)
    down = lit(pic, [160], range(60, 120, 2), 8)
    assert len(across) > len(down) + 8
