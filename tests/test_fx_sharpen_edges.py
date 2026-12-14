"""Resolve's Sharpen Edges (0.215.0): on a picture of noisy flat grey beside a clean step to a lighter grey, the plain
Sharpen makes the noise grainier, Sharpen Edges leaves it as it was while the step gets the same crisp overshoot; a
high Threshold leaves the step alone too, and it works on a Stretch-scaled clip (its mask pair needs distort there)."""
import random
import statistics

import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, fx
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def step(qapp, tmp_path):
    rnd = random.Random(3)
    img = QImage(W, H, QImage.Format.Format_RGB32)
    for y in range(H):
        for x in range(W):
            v = 100 + rnd.randint(-6, 6) if x < W // 2 else 180
            img.setPixel(x, y, QColor(v, v, v).rgb())
    path = str(tmp_path / "step.png")
    img.save(path)
    return path


def look(eng, path, kind=None, scaling=None, **values):
    p = Project(W, H)
    m = p.add_media(path, build.probe(eng, path))
    c = p.place(getattr(m, "id", m), "v1", None, 0, 0, 24)[0]
    if scaling:
        p.set_props([c.id], scaling=scaling)
    if kind:
        i = fx.add(p, c.id, kind)
        if values:
            fx.change(p, c.id, i, **values)
    pic = build.Timeline(eng, p).producer.picture(5)
    noise = statistics.pstdev(pic.pixel(x, y)[0] for x in range(20, 120, 3) for y in range(20, 160, 7))
    edge = [pic.pixel(x, 90)[0] for x in range(W // 2 - 3, W // 2 + 2)]
    return noise, min(edge), max(edge)


def test_edges_sharpened_noise_left_alone(eng, step):
    noise0, low0, high0 = look(eng, step)
    noise_s, low_s, high_s = look(eng, step, "sharpen", amount=2.0)
    noise_e, low_e, high_e = look(eng, step, "sharpen_edges", amount=2.0)
    assert noise_s > noise0 * 2                       # the plain sharpen roughens the flat noise
    assert noise_e < noise0 * 1.3                     # Sharpen Edges doesn't
    assert low_e < low0 - 20 and high_e > high0 + 20  # but the step overshoots as much as with Sharpen
    assert abs(low_e - low_s) <= 6 and abs(high_e - high_s) <= 6


def test_a_high_threshold_leaves_the_step_too(eng, step):
    _n0, low0, high0 = look(eng, step)
    _n, low, high = look(eng, step, "sharpen_edges", amount=2.0, threshold=100.0)
    assert abs(low - low0) <= 4 and abs(high - high0) <= 4


def test_works_on_a_stretched_clip(eng, step, tmp_path):
    # a picture of another shape, Stretch-scaled: its frames carry a forced pixel aspect
    img = QImage(step)
    tall = str(tmp_path / "tall.png")
    img.scaled(160, 180).save(tall)
    noise0, low0, high0 = look(eng, tall, scaling="stretch")
    _n, low, high = look(eng, tall, "sharpen_edges", scaling="stretch", amount=2.0)
    assert low < low0 - 20 and high > high0 + 20
