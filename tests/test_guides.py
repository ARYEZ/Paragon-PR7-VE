"""View > Safe Area: action / title safe boxes, centre cross and thirds grid drawn over the viewer, remembered."""
from PySide6.QtGui import QColor

from test_color import win  # noqa: F401  (the window fixture)

from pr7ve import guides, settings


def test_lines_are_where_resolve_puts_them():
    assert all(abs(a - b) < 1e-9 for a, b in zip(guides.safe_box("action"), (0.035, 0.035, 0.965, 0.965)))
    l, t, r, b = guides.safe_box("title")
    assert abs(l - 0.05) < 1e-9 and abs(b - 0.95) < 1e-9
    assert len(guides.lines({"action", "title"})) == 8
    thirds = guides.lines({"thirds"})
    assert (1 / 3, 0.0, 1 / 3, 1.0) in thirds and (0.0, 2 / 3, 1.0, 2 / 3) in thirds
    h, v = guides.lines({"center"}, aspect=2.0)
    assert abs((h[2] - h[0]) * 2.0 - (v[3] - v[1])) < 1e-9        # equal arms on screen
    assert guides.normal("title,bogus,center") == {"title", "center"}
    assert guides.text({"center", "action"}) == "action,center"
    assert guides.toggle({"action"}, "action") == set()


def brightness(img, x, y):
    c = QColor(img.pixel(int(x), int(y)))
    return c.red() + c.green() + c.blue()


def test_the_viewer_draws_them_and_they_are_remembered(win):
    win.resize(1400, 900)
    win.show()
    win.player.show_current()
    v = win.viewer
    r = v.picture_rect()
    # a point on the thirds line, away from every other guide
    x, y = r.left() + r.width() / 3, r.top() + r.height() * 0.2
    before = v.grab().toImage()
    win.acts["guide_thirds"].trigger()
    assert v.guides == {"thirds"} and settings.get("viewer_guides") == "thirds"
    after = v.grab().toImage()
    dpr = after.devicePixelRatio()
    assert brightness(after, x * dpr, y * dpr) > brightness(before, x * dpr, y * dpr) + 60
    win.toggle_guide("title")
    assert settings.get("viewer_guides") == "title,thirds"
    assert win.acts["guide_title"].isChecked() and not win.acts["guide_action"].isChecked()
    win.set_guides(set())
    assert v.guides == set() and settings.get("viewer_guides") == ""
