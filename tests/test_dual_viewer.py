"""Resolve's dual viewer (Workspace > Single Viewer Mode off) in the real window (offscreen): the source viewer on the
left, the timeline's on the right, each showing its own frame at once; a click (or Q) makes a side the live one."""
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import settings
from pr7ve.main_window import MainWindow
from pr7ve.sample import band


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"]), str(media["blue"])])   # m1, m2, m3
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def centre(viewer):
    img = viewer.image
    assert not img.isNull()
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


def close_to(a, b, tol=40):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_both_viewers_show_their_own_frame(win, qapp):
    win.set_dual_viewer(False)                                     # one viewer, as PR7-VE starts the first time
    assert not win.dual_viewer and win.acts["singleviewer"].isChecked() and not win.source_box.isVisible()
    win.append_media("m2")                                         # the timeline: red
    win.seek(20)
    win.acts["singleviewer"].trigger()                             # Single Viewer Mode off
    qapp.processEvents()
    assert win.dual_viewer and win.source_box.isVisible() and not win.acts["singleviewer"].isChecked()
    assert settings.get_bool("single_viewer", True) is False       # remembered

    win.pool.append.emit("m1")                                     # double-click bands.mp4: into the source viewer
    assert win.viewing == "source"
    win.seek(35)
    assert close_to(centre(win.source_viewer), band(35))           # the source on the left ...
    assert close_to(centre(win.viewer), (255, 0, 0))               # ... and the timeline still on the right
    assert win.source_label.text() == "SOURCE VIEWER" and win.viewer_title.text() == "TIMELINE VIEWER"

    QTest.mouseClick(win.viewer, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))   # a click makes the timeline live
    assert win.viewing == "timeline" and win.player.position == 20
    win.seek(5)
    assert close_to(centre(win.viewer), (255, 0, 0))
    assert close_to(centre(win.source_viewer), band(35))           # the source keeps its frame

    QTest.mouseClick(win.source_viewer, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    assert win.viewing == "source" and win.player.position == 35
    win.acts["toggleviewer"].trigger()                             # Q works as before
    assert win.viewing == "timeline" and win.player.position == 5


def test_an_edit_from_the_source_updates_the_timelines_frame(win):
    win.set_dual_viewer(True)
    win.append_media("m2")                                         # red 0..59
    win.seek(10)
    win.pool.append.emit("m3")                                     # blue in the source viewer
    win.seek(0)
    win.mark(0)
    win.seek(19)
    win.mark(1)
    win.acts["overwriteclip"].trigger()                            # F10: blue at 10..29
    assert win.viewing == "source"
    assert win._tl_pos == 30                                       # the timeline's playhead after the edit ...
    assert close_to(centre(win.viewer), (255, 0, 0))               # ... and its frame there, anew (red again)
    assert close_to(centre(win.source_viewer), (0, 0, 255))


def test_back_to_one_viewer(win):
    win.append_media("m2")
    win.set_dual_viewer(True)
    win.pool.append.emit("m1")
    win.seek(35)
    win.acts["singleviewer"].trigger()                             # on again: one viewer showing the live side
    assert not win.dual_viewer and not win.source_box.isVisible()
    assert win.viewing == "source" and close_to(centre(win.viewer), band(35))
    assert win.viewer_title.text() == "SOURCE VIEWER"
    assert settings.get_bool("single_viewer", True) is True
