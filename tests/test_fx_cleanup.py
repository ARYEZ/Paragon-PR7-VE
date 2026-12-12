"""Noise Reduction, Lens Distortion and Deband (0.56.0): FFmpeg's hqdn3d, lenscorrection and deband through MLT, each
checked on a real picture read back from the built timeline."""
import random

from PySide6.QtGui import QColor, QImage

from pr7ve import build, fx
from tests.test_fx import H, W, one, picture, pics  # noqa: F401  (pics is a fixture)


def spread(values):
    m = sum(values) / len(values)
    return (sum((v - m) ** 2 for v in values) / len(values)) ** 0.5


def noisy(path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    rnd = random.Random(7)
    for y in range(H):
        for x in range(W):
            v = max(0, min(255, int(rnd.gauss(128, 6))))
            img.setPixelColor(x, y, QColor(v, v, v))
    assert img.save(str(path))
    return path


def test_noise_reduction_smooths_noise(eng, tmp_path):
    path = noisy(tmp_path / "noise.png")
    row = lambda p: [build.Timeline(eng, p).producer.picture(5).pixel(x, 90)[0] for x in range(60, 260)]
    p, _c = one(eng, path)
    before = spread(row(p))
    p, _c = one(eng, path, "denoise", spatial=20, temporal=0)
    after = spread(row(p))
    assert before > 4 and after < before * 0.6
    _p, c = one(eng, path, "denoise", spatial=0, temporal=0)          # both at zero: no filter at all
    assert fx.filters(c, 1.0) == []
    _p, c = one(eng, path, "denoise", spatial=10, temporal=5)
    assert [s for s, _ in fx.filters(c, 1.0)] == ["avfilter.bilateral", "avfilter.hqdn3d"]


def test_lens_distortion_bends_an_edge_near_the_corner(eng, tmp_path):
    def bar(q):
        q.fillRect(80, 0, 4, H, QColor("#FFFFFF"))                     # a straight line left of centre
    path = picture(tmp_path / "bar.png", bar)

    def where(p, y):
        pic = build.Timeline(eng, p).producer.picture(5)
        xs = [x for x in range(W // 2) if pic.pixel(x, y)[0] > 128]
        return sum(xs) / len(xs) if xs else None

    p, _c = one(eng, path)
    assert abs(where(p, 90) - where(p, 8)) < 1.5                       # straight
    p, _c = one(eng, path, "lens", amount=-100)                       # barrel: the line bows out at the middle
    assert where(p, 8) < where(p, 90) - 3
    p, _c = one(eng, path, "lens", amount=100)                        # pincushion: the other way
    assert where(p, 8) > where(p, 90) + 3


def test_deband_renders_and_keeps_the_picture(eng, tmp_path):
    def steps(q):
        for i in range(32):
            q.fillRect(i * 10, 0, 10, H, QColor(100 + i, 60 + i // 2, 40))
    path = picture(tmp_path / "steps.png", steps)
    p, _c = one(eng, path)
    plain = build.Timeline(eng, p).producer.picture(5).pixel(155, 90)[:3]
    p, _c = one(eng, path, "deband", strength=100)
    tl = build.Timeline(eng, p)
    assert not tl.problems
    out = tl.producer.picture(5).pixel(155, 90)[:3]
    assert all(abs(a - b) < 12 for a, b in zip(plain, out))          # no visible shift in colour


def test_new_effects_are_listed_with_defaults():
    for kind in ("denoise", "lens", "deband"):
        name, params, hint = fx.EFFECTS[kind]
        assert name and hint and params
        e = fx.new(kind)
        assert all(e[k] == v[3] for k, v in params.items())
