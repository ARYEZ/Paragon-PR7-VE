"""Resolve's Highlight modes (0.203.0): Color > Highlight Mode picks Highlight (the chosen part in colour, the rest
grey), Highlight B/W (the matte in black and white) or Highlight Difference (what the grade changes, brightened); the
choice is remembered and switches Highlight on."""
import numpy as np

from test_color import settle, win  # noqa: F401

from pr7ve import color_page, nodes, settings
from pr7ve.color_page import as_array

CIRCLE = {"shape": "circle", "x": 0.5, "y": 0.5, "w": 0.3, "h": 0.5, "soft": 0.0}


def shown(win):
    return as_array(win.viewer.image)[..., :3].astype(int)


def test_bw_shows_the_matte(win):  # noqa: F811
    win.seek(130)
    win.acts["page_color"].trigger()
    clip = win.project.track("v1").clips[1]
    win.project.set_props([clip.id], **nodes.set_window(clip, 0, CIRCLE))
    win.color.set_value("saturation", 0.0)
    settle(win)
    win.acts["highlightmode_bw"].trigger()
    assert settings.get("highlight_mode") == "bw" and win.color.qual_keys["highlight"].isChecked()
    assert win.acts["highlightmode_bw"].isChecked() and not win.acts["highlightmode_color"].isChecked()
    win.color.show_preview(win.color.current())
    img = shown(win)
    h, w = img.shape[:2]
    assert (img[h // 2, w // 2] > 240).all()              # inside the window: white
    assert (img[4, 4] < 15).all()                         # outside: black
    win.acts["highlightmode_color"].trigger()
    win.color.show_preview(win.color.current())
    img = shown(win)
    assert abs(img[4, 4] - 128).max() <= 2                # the rest mid grey
    assert img[h // 2, w // 2].max() - img[h // 2, w // 2].min() <= 3   # the chosen part as graded (grey here)


def test_difference_shows_what_the_grade_changed(win):  # noqa: F811
    win.seek(130)
    win.acts["page_color"].trigger()
    win.acts["highlightmode_difference"].trigger()
    win.color.show_preview(win.color.current())
    assert shown(win).max() <= 8                          # no grade: nothing changed, black
    win.color.set_value("gain", (0.6, 0.6, 0.6))
    win.color.show_preview(win.color.current())
    before = as_array(win.color.before_image())[..., :3].astype(int)
    img = shown(win)
    h, w = img.shape[:2]
    want = np.clip(np.round(before[h // 2, w // 2] * 0.4) * color_page.DIFF_GAIN, 0, 255)
    assert np.abs(img[h // 2, w // 2] - want).max() <= 4 * color_page.DIFF_GAIN + 2
    win.color.toggle_highlight()                          # Shift+H off: the graded picture again
    win.color.show_preview(win.color.current())
    assert np.abs(shown(win)[h // 2, w // 2] - np.round(before[h // 2, w // 2] * 0.6)).max() <= 6
