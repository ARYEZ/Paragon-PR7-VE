"""Resolve FX Color Stabilizer (0.238.0): a shot whose colour drifts from frame to frame (red and blue wandering,
as when a camera's white balance hunts) comes out steady; Strength 0 leaves it; with BRIGHTNESS TOO off a shot
that only gets brighter and darker is left alone, while one whose tint drifts is still evened out. Real renders."""
import random
import statistics

import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, colorstab, effects, fx
from pr7ve.project import Project

W, H = 160, 90
FRAMES = 60


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def shot(eng, d, name, colour_of):
    """A video of FRAMES one-frame pictures, frame n in colour_of(n), written losslessly."""
    p = Project(W, H)
    for n in range(FRAMES):
        img = QImage(W, H, QImage.Format.Format_RGB32)
        img.fill(QColor(*colour_of(n)))
        path = str(d / f"{name}{n}.png")
        img.save(path)
        m = p.add_media(path, build.probe(eng, path))
        p.place(m.id, "v1", None, n, 0, 0)
    out = str(d / f"{name}.mov")
    assert build.Timeline(eng, p).producer.render(out, None, None, vcodec="ffv1", acodec=None, an=1, f="mov")
    return out


@pytest.fixture(scope="module")
def drifting(eng, tmp_path_factory, qapp):
    rnd = random.Random(7)
    tints = [(rnd.uniform(-35, 35), rnd.uniform(-35, 35)) for _ in range(FRAMES)]
    return shot(eng, tmp_path_factory.mktemp("drift"), "drift",
                lambda n: (round(140 + tints[n][0]), 120, round(110 + tints[n][1])))


@pytest.fixture(scope="module")
def pulsing(eng, tmp_path_factory, qapp):
    return shot(eng, tmp_path_factory.mktemp("pulse"), "pulse",
                lambda n: tuple(round(c * (1.25 if n % 2 else 0.8)) for c in (150, 120, 110)))


def wander(eng, path, **values):
    """Mean frame-to-frame change of red and blue, and of the sum (brightness), over the shot's middle."""
    p = Project(W, H)
    m = p.add_media(path, build.probe(eng, path))
    c = p.place(m.id, "v1", None, 0, 0, FRAMES - 1)[0]
    if values:
        fx.change(p, c.id, fx.add(p, c.id, "color_stab"), **values)
    tl = build.Timeline(eng, p)
    px = [tl.producer.picture(f).pixel(W // 2, H // 2)[:3] for f in range(10, 50)]
    step = lambda ch: statistics.mean(abs(a[ch] - b[ch]) for a, b in zip(px, px[1:]))
    total = statistics.mean(abs(sum(a) - sum(b)) for a, b in zip(px, px[1:]))
    return step(0), step(2), total


def test_drifting_colour_comes_out_steady(eng, drifting):
    red0, blue0, _ = wander(eng, drifting)
    red1, blue1, _ = wander(eng, drifting, strength=100.0, smooth=25.0)
    assert red0 > 12 and blue0 > 12
    assert red1 < red0 * 0.35 and blue1 < blue0 * 0.35, (red0, blue0, red1, blue1)


def test_strength_zero_leaves_it(eng, drifting):
    red0, blue0, _ = wander(eng, drifting)
    red1, blue1, _ = wander(eng, drifting, strength=0.0)
    assert abs(red1 - red0) < 0.5 and abs(blue1 - blue0) < 0.5


def test_brightness_off_keeps_exposure_changes(eng, pulsing, drifting):
    _, _, raw = wander(eng, pulsing)
    _, _, both = wander(eng, pulsing, strength=100.0, smooth=25.0)
    _, _, colour_only = wander(eng, pulsing, strength=100.0, smooth=25.0, brightness=0.0)
    assert both < raw * 0.35                      # brightness evened out too
    assert colour_only > raw * 0.8                # left: it's exposure, not colour
    red0, _, _ = wander(eng, drifting)
    red1, _, _ = wander(eng, drifting, strength=100.0, smooth=25.0, brightness=0.0)
    assert red1 < red0 * 0.5                      # a tint drift is still evened out


def test_gains_and_keys():
    flat = [(0.5, 0.4, 0.3)] * 10
    assert colorstab.keys(colorstab.gains(flat, fx.new("color_stab"))) is None
    g = colorstab.gains([(0.4, 0.4, 0.4), (0.6, 0.4, 0.4)] * 5, {**fx.new("color_stab"), "smooth": 9.0})
    assert g[0][0] > 1.1 and g[1][0] < 0.9 and abs(g[0][1] - 1) < 1e-6
    assert effects.preview("fx.color_stab") is not None
