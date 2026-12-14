"""Resolve's False Color (0.194.0) as a viewer aid: brightness bands in the family's colours (crushed, middle grey,
one stop over, highlights, clipping), the rest grey; only the viewer changes (not the scopes or a render)."""
import numpy as np
from test_color import settle, win  # noqa: F401  (the bands clip at 0..99, the red one at 100..159)

from pr7ve import falsecolor
from pr7ve.color_page import as_array


def grey(v):
    return np.full((2, 2, 3), v, np.uint8)


def test_the_bands():
    assert falsecolor.band_of(0.0) == "Crushed" and falsecolor.band_of(0.44) == "Middle grey"
    assert falsecolor.band_of(0.65) == "One stop over" and falsecolor.band_of(1.0) == "Clipping"
    assert tuple(falsecolor.apply(grey(255))[0, 0]) == (244, 53, 58)        # clipping: the family red
    assert tuple(falsecolor.apply(grey(0))[0, 0]) == (110, 11, 74)          # crushed
    assert tuple(falsecolor.apply(grey(113))[0, 0]) == (240, 56, 140)       # ~44 %: middle grey's pink
    mid = falsecolor.apply(grey(64))[0, 0]                                   # 25 %: grey, dimmed
    assert mid[0] == mid[1] == mid[2] and abs(int(mid[0]) - 48) <= 1


def test_every_band_colour_is_the_familys():
    """No green, blue, purple, yellow or cyan: hues within ~318 -> 0 -> 42 degrees, or near-greys."""
    import colorsys
    for *_r, colour in falsecolor.BANDS:
        if colour is None:
            continue
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in colour))
        hue = h * 360
        assert s < 0.25 or hue >= 310 or hue <= 42, colour


def test_only_the_viewer_changes(win):  # noqa: F811
    win.seek(120)
    win.acts["videoscopes"].trigger()
    settle(win)
    plain = as_array(win.viewer.image)
    scoped = win.scopes_window.scopes.rgb.copy()
    win.acts["falsecolor"].trigger()
    settle(win)
    assert win.false_color
    shown = as_array(win.viewer.image)
    assert np.abs(shown.astype(int) - plain.astype(int)).max() > 40
    np.testing.assert_allclose(win.scopes_window.scopes.rgb, scoped, atol=0.01)   # the scopes see the picture
    win.acts["falsecolor"].trigger()
    settle(win)
    assert np.abs(as_array(win.viewer.image).astype(int) - plain.astype(int)).max() <= 2
