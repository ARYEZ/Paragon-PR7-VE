"""Resolve's Workspace > Video Scopes (0.193.0): a floating scopes window that follows the viewer on every page, the
COLOR page's graded picture included; Ctrl+Shift+W opens and closes it, and its mode is remembered."""
import numpy as np
from test_color import settle, win  # noqa: F401  (the bands clip at 0..99, the red one at 100..159)

from pr7ve import settings


def _mean(w):
    return w.scopes.rgb.reshape(-1, 3).mean(axis=0)


def test_it_follows_the_viewer(win):  # noqa: F811
    win.seek(120)                                       # the red clip
    win.acts["videoscopes"].trigger()
    w = win.scopes_window
    assert w.isVisible() and win.acts["videoscopes"].isChecked()
    settle(win)
    red = _mean(w)
    assert red[0] > red[1] + 0.3                        # what the viewer shows: red
    win.seek(5)                                         # the bands clip
    settle(win)
    assert np.abs(_mean(w) - red).max() > 0.1
    win.acts["videoscopes"].trigger()                   # again: closed
    assert not w.isVisible() and not win.acts["videoscopes"].isChecked()


def test_the_color_page_preview_and_modes(win):  # noqa: F811
    win.seek(120)
    win.acts["page_color"].trigger()
    win.acts["videoscopes"].trigger()
    settle(win)
    w = win.scopes_window
    before = _mean(w)
    win._knob_begin()
    win.color.set_value("saturation", 0.0)               # grey: the scopes see the graded preview
    settle(win)
    win.seek(121)
    settle(win)
    after = _mean(w)
    assert np.ptp(after) < 0.03 < np.ptp(before)
    w.keys["parade"].click()
    assert w.scopes.mode == "parade" and settings.get("video_scopes_mode") == "parade"
    w.close()
    assert not win.acts["videoscopes"].isChecked()
