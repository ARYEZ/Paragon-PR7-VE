"""Timeline Proxy Resolution: the viewer's frames at most half / a quarter of the project's size."""
from test_color import win  # noqa: F401  (the window fixture)

from pr7ve import settings


def shown_width(win):
    win.player.show_current()
    return win.player.size[0]


def test_frames_are_capped_and_remembered(win):
    win.viewer._emit_size()
    full = shown_width(win)
    pw = win.project.width
    win.set_play_res("half")
    assert shown_width(win) <= pw // 2 and shown_width(win) == min(full, pw // 2 - (pw // 2) % 2)
    w, h = win.player.size
    assert abs(w / h - win.project.width / win.project.height) < 0.05     # the shape is kept
    win.acts["playres_quarter"].trigger()
    assert shown_width(win) <= pw // 4
    assert settings.get("play_res") == "quarter"
    assert win.acts["playres_quarter"].isChecked() and not win.acts["playres_half"].isChecked()
    win.set_play_res("full")
    assert shown_width(win) == full
    assert settings.get("play_res") == "full"


def test_a_bigger_viewer_is_capped_at_the_project_size(win):
    win.set_play_res("half")
    win._viewer_resized(4000, 2250)                  # a 4K screen's viewer
    assert win.player.size[0] == win.project.width // 2
    win.set_play_res("full")
    win._viewer_resized(300, 168)
    assert win.player.size == (300, 168)
