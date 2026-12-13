"""Resolve's Live Media Preview (0.137.0): the analyser keeps SCRUB_FRAMES pictures across each video file, and
moving the pointer across a thumbnail in the media pool shows the picture at that point of the file (painted in the
thumbnail); Playback > Live Media Preview switches it (remembered)."""
from conftest import band
from PySide6.QtCore import QPointF
from PySide6.QtGui import QImage, QPainter

from pr7ve import pool, settings
from test_color import win  # noqa: F401 (the window with the bands clip)


def test_frames_spread_over_the_file():
    assert [pool.scrub_frame(i, 4, 100) for i in range(4)] == [12, 37, 62, 87]
    assert pool.scrub_frame(0, 1, 1) == 0
    assert pool.scrub_index(0.0, 16) == 0 and pool.scrub_index(1.0, 16) == 15 and pool.scrub_index(0.5, 16) == 8


def same_band(rgb, n):
    """`rgb` is band n's colour rather than any other band's (small pictures come out a little off the full-size
    colours, so the nearest band is what's compared)."""
    def dist(k):
        return sum((a - b) ** 2 for a, b in zip(rgb, band(k)))
    return dist(n) == min(dist(k) for k in range(0, 100, 10)) and dist(n) < 50 ** 2


def thumb_pixel(win, index):
    """The centre pixel of the thumbnail painted for `index`."""
    view = win.pool.view
    rect = view.visualRect(index)
    img = QImage(rect.size(), QImage.Format.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    p.translate(-rect.left(), -rect.top())
    from PySide6.QtWidgets import QStyleOptionViewItem
    opt = QStyleOptionViewItem()
    opt.rect = rect
    win.pool.thumb_delegate.paint(p, opt, index)
    p.end()
    c = img.pixelColor(rect.width() // 2 + 20, 40)
    return c.red(), c.green(), c.blue()


def test_hovering_scrubs_the_thumbnail(win):
    pv = win.pool
    pv.set_mode("thumbs", save=False)
    m = win.project.media["m1"]
    strip = win.analyser.strips.get("m1")
    assert strip and len(strip) == min(pool.SCRUB_FRAMES, m.frames)
    # each picture is the file's frame: the bands sample changes colour every 10 frames
    for i in (0, len(strip) // 2, len(strip) - 1):
        img = strip[i]
        c = img.pixelColor(img.width() // 2, img.height() // 2)
        assert same_band((c.red(), c.green(), c.blue()), pool.scrub_frame(i, len(strip), m.frames)), i
    row = [x.id for x in pv.model.items].index("m1")
    index = pv.model.index(row)
    rect = pv.view.visualRect(index)
    resting = thumb_pixel(win, index)
    for frac in (0.05, 0.95):
        pv.scrub_at(QPointF(rect.left() + 3 + (rect.width() - 6) * frac, rect.top() + 30))
        assert pv.hover[0] == "m1" and abs(pv.hover[1] - frac) < 0.02
        n = pool.scrub_frame(pool.scrub_index(pv.hover[1], len(strip)), len(strip), m.frames)
        assert same_band(thumb_pixel(win, index), n), frac
    pv.scrub_at(None)
    assert pv.hover is None and thumb_pixel(win, index) == resting
    win.acts["livepreview"].trigger()                       # off: hovering shows the thumbnail
    assert not pv.hover_scrub and not settings.get_bool("live_preview", True)
    pv.scrub_at(QPointF(rect.left() + 3 + (rect.width() - 6) * 0.95, rect.top() + 30))
    assert pv.hover is None
    win.acts["livepreview"].trigger()
    assert pv.hover_scrub
