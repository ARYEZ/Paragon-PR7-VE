"""The COLOR page's mini timeline (0.445.0, Resolve's): hidden at first; Color > Mini Timeline shows it (remembered);
it draws every visible video track's clips to scale, top track first, graded clips marked, the current clip named;
a click moves the playhead to the frame under it."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from test_color import settle, win  # noqa: F401  (fixture)

from pr7ve import settings


def test_show_and_lanes(win):
    win.acts["page_color"].trigger()
    mini = win.color.mini
    assert not mini.isVisibleTo(win.color) and not win.acts["minitimeline"].isChecked()
    p = win.project
    bands, red = p.track("v1").clips
    v2 = p.add_track("video")
    p.place(bands.media, v2.id, None, 10, 0, 9)
    win._rebuild()
    win.color.choose(red.id)
    win.edit(lambda q: q.find(red.id)[1].props.update({"saturation": 0.0}), "Grey")
    settle(win)
    win.acts["minitimeline"].trigger()
    assert mini.isVisibleTo(win.color) and settings.get("color_mini_timeline") == "1"
    top = p.track(v2.id).clips[0]
    assert mini.lanes == [[(top.start, top.end, False, top.id)],
                          [(bands.start, bands.end, False, bands.id), (red.start, red.end, True, red.id)]]
    assert mini.current == red.id and mini.length == p.length
    win.acts["minitimeline"].trigger()
    assert not mini.isVisibleTo(win.color) and settings.get("color_mini_timeline") == "0"


def test_click_moves_the_playhead(win):
    win.acts["page_color"].trigger()
    win.color.set_mini_timeline(True)
    mini = win.color.mini
    mini.resize(408, mini.height())
    target = win.project.length // 2
    x = mini.x_of(target)
    ev = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(x, 5), QPointF(x, 5), Qt.MouseButton.LeftButton,
                     Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    mini.mousePressEvent(ev)
    QApplication.processEvents()
    assert abs(win._tl_frame() - target) <= 1
    settle(win)
    assert abs(mini.position - win._tl_frame()) <= 1
    win.color.set_mini_timeline(False)
