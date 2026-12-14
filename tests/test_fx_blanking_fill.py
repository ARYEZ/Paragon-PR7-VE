"""Blanking Fill (0.211.0): a tall picture in a wide frame, read back from the built timeline. Its bars are filled
with a blurred, enlarged copy of it; the picture itself is untouched; Fill clips and same-shape media get nothing."""
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx
from tests.test_fx import W, H, lum, one, px


@pytest.fixture
def tall(tmp_path, qapp):
    """90 x 180: orange top half, pink bottom half (Fit leaves bars 115 px wide either side)."""
    img = QImage(90, 180, QImage.Format.Format_RGB32)
    p = QPainter(img)
    p.fillRect(0, 0, 90, 90, QColor("#FF7A1A"))
    p.fillRect(0, 90, 90, 90, QColor("#E8264A"))
    p.end()
    path = tmp_path / "tall.png"
    assert img.save(str(path))
    return str(path)


def test_bars(eng):
    (fl, fr, ft, fb), zoom = fx.fill_bars(90, 180, W, H)
    assert abs(fl - 115 / 320) < 1e-9 and fr == fl and ft == fb == 0 and abs(zoom - 320 / 90) < 1e-9
    assert fx.fill_bars(640, 360, W, H) is None


def test_the_bars_fill_and_the_picture_stays(eng, tall):
    p, _c = one(eng, tall)
    assert lum(px(eng, p, 20, 40)) < 8 and lum(px(eng, p, 300, 140)) < 8            # black bars without it
    plain = [px(eng, p, x, y) for x, y in ((160, 40), (160, 140), (125, 20))]
    p, c = one(eng, tall, "blanking_fill", blur=0, brightness=100)
    top, bottom = px(eng, p, 20, 20), px(eng, p, 300, 160)
    assert top[0] > 200 and 90 < top[1] < 150 and top[2] < 60, top              # orange, from the enlarged copy
    assert bottom[0] > 200 and bottom[1] < 70, bottom                            # pink below
    got = [px(eng, p, x, y) for x, y in ((160, 40), (160, 140), (125, 20))]
    assert all(abs(a - b) <= 3 for g, q in zip(got, plain) for a, b in zip(g, q)), (got, plain)  # the picture kept
    col = [px(eng, p, 160, y)[1] for y in range(84, 97)]                        # orange (G 122) to pink (G 38)
    assert sum(1 for g in col if 50 < g < 110) <= 2, col                        # still a sharp edge
    fx.change(p, c.id, 0, blur=60, brightness=50)                                # blurred and dimmed
    mid = px(eng, p, 20, 90)                                                     # the colours meet here: mixed
    assert 60 < mid[0] < 160, mid
    assert lum(px(eng, p, 20, 10)) < lum(top) * 0.7


def test_nothing_without_bars(eng, tall, tmp_path):
    p, c = one(eng, tall, "blanking_fill")
    p.set_props([c.id], scaling="fill")                                          # no bars: Fill covers the frame
    assert build.Timeline(eng, p).producer and fx.filters(c, 1.0)[0][0] == fx.BLANK_FILL
    t = build.Timeline(eng, p)
    assert not any(f for f in getattr(t, "problems", []) if "blanking" in str(f).lower())
    q, _c = one(eng, tall)
    q.set_props([_c.id], scaling="fill")
    assert px(eng, p, 20, 20) == px(eng, q, 20, 20)
