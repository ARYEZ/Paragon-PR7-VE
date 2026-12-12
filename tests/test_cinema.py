"""Resolve's Cinema Viewer (P / Ctrl+F) and Select Clips at Playhead (Shift+V), in a real window (offscreen)."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from pr7ve import edits
from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"])])
    w.append_media("m1")                     # bands: video + sound, 0..99
    w.append_media("m2")                     # red: 100..159
    qapp.processEvents()
    yield w
    w.player.stop()
    if w.cinema is not None:
        w.cinema.close()
    w.answers["unsaved"] = "discard"
    w.close()


def centre(img):
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


def test_cinema_viewer_shows_the_frame_and_takes_the_keys(win, qapp):
    a = win.acts["cinema"]
    assert {k.toString() for k in a.shortcuts()} == {"P", "Ctrl+F"}
    win.seek(130)
    qapp.processEvents()
    a.trigger()
    cv = win.cinema
    assert cv is not None and cv.isVisible() and cv.isFullScreen()
    assert not cv.viewer.safe
    assert centre(cv.viewer.image) == centre(win.viewer.image) and centre(cv.viewer.image)[0] > 200   # red.mp4
    win.player.frame_size(320, 180)                         # what the cinema window asked for is used until it closes
    cv.resized.emit(640, 360)
    assert win.player.size == (640, 360)
    win.viewer.resized.emit(200, 112)                       # the main viewer doesn't override it meanwhile
    assert win.player.size == (640, 360)
    win.seek(30)                                            # frames keep coming to the cinema window
    qapp.processEvents()
    assert centre(cv.viewer.image) == centre(win.viewer.image) and centre(cv.viewer.image)[0] < 200
    assert win.acts["selectforward"] in cv.actions()        # the window's keys work there
    QTest.keyClick(cv, Qt.Key.Key_Escape)
    qapp.processEvents()
    assert win.cinema is None and not cv.isVisible()
    a.trigger()
    assert win.cinema is not None
    a.trigger()                                             # P again leaves
    assert win.cinema is None


def test_shift_v_selects_the_clips_under_the_playhead(win, qapp):
    assert win.acts["selectatplayhead"].shortcut().toString() == "Shift+V"
    v1 = win.project.video_tracks()[0]
    a1 = win.project.audio_tracks()[0]
    win.seek(40)
    win.acts["selectatplayhead"].trigger()
    assert win.tl.selected == {v1.clips[0].id, a1.clips[0].id}
    win.seek(130)
    win.acts["selectatplayhead"].trigger()
    assert win.tl.selected == {v1.clips[1].id} | {c.id for c in a1.clips if c.start <= 130 < c.end}
    v1.locked = True
    win.seek(40)
    win.tl.linked = False
    win.acts["selectatplayhead"].trigger()
    assert win.tl.selected == {a1.clips[0].id}             # a locked track's clip isn't chosen
    assert edits.clips_at(win.project, 999) == []
