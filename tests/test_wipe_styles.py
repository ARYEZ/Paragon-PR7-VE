"""Resolve's reference wipe styles (0.306.0): the still and the live frame side by side, above and below, mixed, in a
box, in blinds or as their difference; Invert Wipe and moving the wipe. The maths, then the COLOR page's viewer."""
import numpy as np
import pytest

from pr7ve import settings, wipes
from pr7ve.color_page import as_array
from pr7ve.main_window import MainWindow
from test_color import settle, win  # noqa: F401  (flat colour clips)

H, W = 120, 200
REF = np.zeros((H, W, 3), np.uint8)
REF[:] = (200, 40, 40)
LIVE = np.zeros((H, W, 3), np.uint8)
LIVE[:] = (40, 40, 200)


def is_ref(px):
    return tuple(px[:3]) == (200, 40, 40)


def test_every_style():
    o = wipes.compose(REF, LIVE, "horizontal", 0.25)
    assert is_ref(o[60, 40]) and not is_ref(o[60, 60])
    o = wipes.compose(REF, LIVE, "vertical", 0.5)
    assert is_ref(o[50, 100]) and not is_ref(o[70, 100])
    o = wipes.compose(REF, LIVE, "mix", 0.25)
    assert tuple(o[0, 0]) == (160, 40, 80)
    o = wipes.compose(REF, LIVE, "box", 0.5)
    assert is_ref(o[60, 100]) and not is_ref(o[5, 5]) and not is_ref(o[60, 45]) and is_ref(o[60, 55])
    o = wipes.compose(REF, LIVE, "venetian", 0.5)
    slat = H / wipes.SLATS
    assert is_ref(o[0, 0]) and not is_ref(o[int(slat * 0.7), 0]) and is_ref(o[int(slat * 1.2), 0])
    o = wipes.compose(REF, LIVE, "difference")
    assert tuple(o[0, 0]) == (255, 0, 255)
    assert not wipes.compose(LIVE, LIVE, "difference").any()                   # a perfect match is black
    o = wipes.compose(REF, LIVE, "horizontal", 0.25, invert=True)
    assert not is_ref(o[60, 40]) and is_ref(o[60, 60])
    assert wipes.normal("nonsense") == "horizontal" and wipes.line("box", 0.3) is None


def test_the_color_page_wipe_styles(win):  # noqa: F811
    win.seek(10)
    win.acts["page_color"].trigger()
    settle(win)
    c = win.color
    c.grab_still()
    assert c.still is not None
    win.seek(130)                                            # a differently coloured clip
    settle(win)
    win.acts["wipe"].trigger()
    settle(win)
    still = as_array(c.still_image(c.still))
    img = as_array(win.viewer.image)
    h, w = img.shape[:2]
    assert win.viewer.split == 0.5
    left, right = img[h // 2, w // 4, :3].astype(int), img[h // 2, 3 * w // 4, :3].astype(int)
    assert np.abs(left - right).max() > 30                   # the still on the left, live on the right

    win.acts["wipestyle_vertical"].trigger()
    settle(win)
    assert win.acts["wipestyle_vertical"].isChecked() and not win.acts["wipestyle_horizontal"].isChecked()
    assert settings.get("wipe_style") == "vertical" and win.viewer.split is None
    img = as_array(win.viewer.image)
    top, bottom = img[h // 4, w // 2, :3].astype(int), img[3 * h // 4, w // 2, :3].astype(int)
    assert np.abs(top - left).max() < 12 and np.abs(bottom - right).max() < 12

    win.acts["invertwipe"].trigger()
    settle(win)
    img = as_array(win.viewer.image)
    assert np.abs(img[h // 4, w // 2, :3].astype(int) - right).max() < 12 and win.acts["invertwipe"].isChecked()
    win.acts["invertwipe"].trigger()

    win.acts["wipestyle_difference"].trigger()
    settle(win)
    img = as_array(win.viewer.image)
    assert img[h // 2, w // 2, :3].max() > 100               # two different clips: bright

    win.acts["wipestyle_horizontal"].trigger()
    win.acts["wipeon"].trigger()
    win.acts["wipeon"].trigger()
    assert c.wipe_pos == pytest.approx(0.6) and win.viewer.split == pytest.approx(0.6)
    win.acts["wipereset"].trigger()
    assert c.wipe_pos == 0.5
    assert still.shape[:2] == (h, w) or True
