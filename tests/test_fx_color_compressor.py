"""Resolve's Color Compressor (0.208.0): hues within Range of Hue move towards it (all the way at Compress 100), hues
outside stay, greys stay, light kept. Read back from the built timeline."""
import colorsys

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter
from test_fx_flicker_emboss import H, W, eng, one_clip, rgb  # noqa: F401

from pr7ve import build, effects, fx


def hsv(deg, s=0.8, v=0.85):
    return QColor(*[int(round(c * 255)) for c in colorsys.hsv_to_rgb(deg / 360, s, v)])


@pytest.fixture
def patches(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    p = QPainter(img)
    p.fillRect(0, 0, W // 3, H, hsv(40))          # 15 degrees from the target (25)
    p.fillRect(W // 3, 0, W // 3, H, hsv(200))    # far away
    p.fillRect(2 * W // 3, 0, W - 2 * W // 3, H, QColor(128, 128, 128))
    p.end()
    path = tmp_path / "patches.png"
    assert img.save(str(path))
    return path


def hue_of(px):
    return colorsys.rgb_to_hsv(*(np.asarray(px) / 255))[0] * 360


def render(eng, path, **params):
    p, clip = one_clip(eng, path)
    if params:
        fx.add(p, clip.id, "color_compressor")
        fx.change(p, clip.id, 0, **params)
    tl = build.Timeline(eng, p)
    a = rgb(tl.producer, 3)
    tl.close()
    return a


def test_near_hues_move_far_ones_stay(eng, patches):
    dry = render(eng, patches)
    wet = render(eng, patches, hue=25, range=30, strength=100)
    near0, near1 = hue_of(dry[90, 50]), hue_of(wet[90, 50])
    assert abs(near0 - 40) < 4 and abs(near1 - 25) < 4                # pulled onto the target
    assert abs(hue_of(wet[90, 160]) - hue_of(dry[90, 160])) < 2       # 200 degrees: outside the range
    assert np.abs(wet[90, 280] - dry[90, 280]).max() <= 2             # grey untouched
    luma = lambda px: px @ [0.2126, 0.7152, 0.0722]
    assert abs(luma(wet[90, 50]) - luma(dry[90, 50])) < 6             # light kept


def test_half_strength_goes_half_way(eng, patches):
    half = hue_of(render(eng, patches, hue=25, range=30, strength=50)[90, 50])
    assert 28 < half < 37


def test_table_is_identity_outside():
    t = fx.compressor_table(dict(hue=25, range=10, strength=100), 9)
    axis = np.linspace(0, 1, 9)
    assert np.allclose(t[0, 0, :, 0], axis, atol=1e-5) and np.allclose(t[0, 0, :, 1], 0, atol=1e-5)   # pure reds


def test_listed():
    assert "fx.color_compressor" in effects.TABS["EFFECTS"]
