"""Timeline Scroll Mode (0.391.0, Resolve's View menu): while playing, Page turns a page when the playhead leaves the
view, Smooth keeps the playhead in the middle, No Scroll leaves the view alone; the choice reaches the AUDIO
timeline too, ticks its menu item and is remembered."""
from test_window import win  # noqa: F401  (fixture)

from pr7ve import settings


def test_the_three_modes(win):
    tl = win.tl
    span = tl.visible_frames()
    assert tl.scroll_mode == "page"
    tl.first = 0
    tl.follow(span // 2)
    assert tl.first == 0                                # still in view: no page turn
    tl.follow(span + 5)
    assert tl.first == span + 5 - span // 10           # the next page
    win.set_scroll_mode("smooth")
    assert win.audio.tl.scroll_mode == "smooth" and win.acts["scroll_smooth"].isChecked()
    assert not win.acts["scroll_page"].isChecked()
    tl.first = 0
    tl.follow(10)
    assert tl.first == 0                                # near the start: the view can't go before frame 0
    tl.follow(3 * span)
    assert tl.first == 3 * span - span // 2            # the playhead sits in the middle
    tl.follow(3 * span + 7)
    assert tl.first == 3 * span + 7 - span // 2        # and the timeline slides under it
    win.set_scroll_mode("none")
    before = tl.first
    tl.follow(10 * span)
    assert tl.first == before and tl.playhead == 10 * span
    assert settings.get("timeline_scroll", "") == "none"
    win.set_scroll_mode("bogus")
    assert tl.scroll_mode == "page"
