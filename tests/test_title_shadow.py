"""Resolve's Text drop shadow (0.319.0): its colour, angle and opacity. The defaults draw the shadow exactly where
and as dark as before (black, 66.7 %, down and right)."""
import numpy as np

from pr7ve import titles
from pr7ve.project import TITLE

W, H = 640, 360


def arr(img):
    img = img.convertToFormat(img.Format.Format_RGBA8888)
    return np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.width(), 4).astype(int)


def values(**kw):
    return {**TITLE, "text": "I", "size": 200.0, "shadow": 12.0, "softness": 0.0, **kw}


def shadow_part(img, plain):
    """Pixels the shadow adds: visible here, see-through without a shadow."""
    return (img[..., 3] > 40) & (plain[..., 3] < 5)


def centre(mask):
    ys, xs = np.nonzero(mask)
    return xs.mean(), ys.mean()


def test_defaults_match_the_old_shadow(qapp):
    v = values()
    assert titles.shadow_offset(v) == (12.000000000000002, 12.000000000000002) or \
        np.allclose(titles.shadow_offset(v), (12.0, 12.0))
    c = titles.shadow_colour(v)
    assert (c.red(), c.green(), c.blue(), c.alpha()) == (0, 0, 0, 170)


def test_angle_moves_the_shadow(qapp):
    plain = arr(titles.render(values(shadow=0.0), W, H, W, H))
    lx, ly = centre(plain[..., 3] > 250)
    seen = {}
    for angle in (-45.0, 0.0, 90.0, 180.0):
        img = arr(titles.render(values(shadow_angle=angle), W, H, W, H))
        seen[angle] = centre(shadow_part(img, plain))
    rx, ry = seen[0.0]
    assert rx > lx + 5 and abs(ry - ly) < 3        # right
    ux, uy = seen[90.0]
    assert uy < ly - 5 and abs(ux - lx) < 3        # up
    bx, by = seen[180.0]
    assert bx < lx - 5 and abs(by - ly) < 3        # left
    dx, dy = seen[-45.0]
    assert dx > lx + 3 and dy > ly + 3             # down and right


def test_colour_and_opacity(qapp):
    plain = arr(titles.render(values(shadow=0.0), W, H, W, H))
    img = arr(titles.render(values(shadow_color="#DE0639", shadow_opacity=100.0, shadow_angle=0.0), W, H, W, H))
    part = shadow_part(img, plain) & (img[..., 3] > 250)
    assert part.sum() > 100
    assert np.abs(img[part][:, :3] - [0xDE, 0x06, 0x39]).max(axis=1).mean() < 4
    half = arr(titles.render(values(shadow_color="#DE0639", shadow_opacity=50.0, shadow_angle=0.0), W, H, W, H))
    a = half[shadow_part(half, plain)][:, 3]
    assert abs(np.median(a) - 128) <= 3
    none = arr(titles.render(values(shadow_opacity=0.0), W, H, W, H))
    assert not shadow_part(none, plain).any()


def test_panel_sets_them(qapp):
    from pr7ve.title_panel import TitlePanel
    panel = TitlePanel()
    assert {"shadow_angle", "shadow_opacity"} <= set(panel.knobs)
    assert panel.shadow_colour is not None
