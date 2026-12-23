"""View > Guides (0.439.0): another frame shape (4:3 ... 9:16) centred over the viewer's picture with the outside
dimmed, one at a time, remembered with the safe areas; never rendered."""
from PySide6.QtGui import QColor

from test_color import win  # noqa: F401  (the window fixture)

from pr7ve import guides, settings


def test_boxes_and_mattes():
    l, t, r, b = guides.aspect_box("a239", 16 / 9)
    assert l == 0 and r == 1 and abs((b - t) - (16 / 9) / 2.39) < 1e-9 and abs(t - (1 - b)) < 1e-9
    l, t, r, b = guides.aspect_box("a916", 16 / 9)
    assert t == 0 and b == 1 and abs((r - l) * 16 / 9 - 9 / 16) < 1e-9
    assert len(guides.mattes({"a239"}, 16 / 9)) == 2 and len(guides.mattes({"a43"} - {"a43"}, 16 / 9)) == 0
    assert len(guides.mattes({"a133"}, 16 / 9)) == 2               # bars left and right
    assert guides.toggle({"a239", "title"}, "a133") == {"a133", "title"}   # one shape at a time
    assert guides.toggle({"a133"}, "a133") == set()
    assert guides.normal("a185,odd,center") == {"a185", "center"}
    assert guides.text({"a185", "action"}) == "action,a185"
    assert len(guides.lines({"a185"})) == 4


def lum(img, x, y):
    c = QColor(img.pixel(int(x), int(y)))
    return c.red() + c.green() + c.blue()


def test_the_viewer_dims_outside(win):  # noqa: F811
    win.resize(1400, 900)
    win.show()
    win.seek(20)
    win.player.show_current()
    v = win.viewer
    r = v.picture_rect()
    before = v.grab().toImage()
    dpr = before.devicePixelRatio()
    win.acts["guide_a239"].trigger()
    assert v.guides == {"a239"} and settings.get("viewer_guides") == "a239"
    after = v.grab().toImage()
    top = (r.left() + r.width() * 0.5, r.top() + r.height() * 0.03)         # in the dimmed bar
    mid = (r.left() + r.width() * 0.5, r.top() + r.height() * 0.5)          # inside the frame
    b0, b1 = lum(before, top[0] * dpr, top[1] * dpr), lum(after, top[0] * dpr, top[1] * dpr)
    assert b0 > 60 and b1 < b0 * 0.7
    assert abs(lum(after, mid[0] * dpr, mid[1] * dpr) - lum(before, mid[0] * dpr, mid[1] * dpr)) < 10
    win.acts["guide_a916"].trigger()
    assert v.guides == {"a916"} and win.acts["guide_a916"].isChecked() and not win.acts["guide_a239"].isChecked()
    win.set_guides(set())
