"""Resolve's Gamut Mapping (0.254.0): saturation past Knee % of the limit eased back so nothing passes the limit; hue,
light, gentle colours and greys kept. Read back from the built timeline."""
import colorsys

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter
from test_fx_flicker_emboss import H, W, eng, one_clip, rgb  # noqa: F401

from pr7ve import build, effects, fx


@pytest.fixture
def patches(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    p = QPainter(img)
    p.fillRect(0, 0, W // 3, H, QColor(230, 20, 60))           # loud: saturation ~0.91
    p.fillRect(W // 3, 0, W // 3, H, QColor(200, 160, 140))    # gentle: ~0.30
    p.fillRect(2 * W // 3, 0, W - 2 * W // 3, H, QColor(128, 128, 128))
    p.end()
    path = tmp_path / "patches.png"
    assert img.save(str(path))
    return path


def hsv(px):
    return colorsys.rgb_to_hsv(*(np.asarray(px, float) / 255))


def render(eng, path, **params):
    p, clip = one_clip(eng, path)
    fx.add(p, clip.id, "gamut_map")
    fx.change(p, clip.id, 0, **params)
    tl = build.Timeline(eng, p)
    a = rgb(tl.producer, 3)
    tl.close()
    return a


def luma(px):
    return np.asarray(px, float) @ [0.2126, 0.7152, 0.0722]


def test_loud_colours_come_inside_the_limit(eng, patches):
    p, clip = one_clip(eng, patches)
    tl = build.Timeline(eng, p)
    dry = rgb(tl.producer, 3)
    tl.close()
    wet = render(eng, patches, limit=70, knee=80)
    h0, s0, _ = hsv(dry[90, 50])
    h1, s1, _ = hsv(wet[90, 50])
    assert s0 > 0.85 and s1 < 0.72                              # past the limit before, inside it after
    assert abs((h1 - h0 + 0.5) % 1 - 0.5) * 360 < 4             # hue kept
    assert abs(luma(wet[90, 50]) - luma(dry[90, 50])) < 6       # light kept
    assert np.abs(wet[90, 160].astype(int) - dry[90, 160]).max() <= 3   # under the knee: untouched
    assert np.abs(wet[90, 280].astype(int) - dry[90, 280]).max() <= 2   # grey untouched


class _Clip:
    def __init__(self, **values):
        self.props = {"fx": [dict(fx.new("gamut_map"), **values)]}


def test_off_at_the_top():
    assert [s for s, _ in fx._static_filters(_Clip(limit=100, knee=100))] == []
    assert [s for s, _ in fx._static_filters(_Clip())] == ["avfilter.lut3d"]


def test_curve_never_passes_the_limit():
    s = np.linspace(0, 1, 101)
    out = fx.gamut_saturation(s, 80, 50)
    assert np.all(np.diff(out) >= -1e-9) and out.max() < 0.8
    assert np.allclose(out[s <= 0.4], s[s <= 0.4])
    t = fx.gamut_table(dict(limit=60, knee=0), 9)
    greys = t[np.arange(9), np.arange(9), np.arange(9)]
    assert np.allclose(greys, np.linspace(0, 1, 9)[:, None], atol=1e-5)


def test_listed():
    assert "fx.gamut_map" in effects.TABS["EFFECTS"]
