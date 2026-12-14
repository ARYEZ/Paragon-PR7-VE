"""The AUDIO timeline's CURVES: a track's fader automation drawn as a line; Alt+click adds a point, a drag moves it
(between its neighbours), a double-click removes it; each is one Undo step."""
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import automation


@pytest.fixture
def win(qapp, media):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.answers["say"] = lambda kind, text: None
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    w.resize(1640, 1000)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    w.show_page("AUDIO")
    w.audio.sync = True
    QTest.qWait(50)
    yield w
    w.close()


def at(tl, t, frame, db):
    lane = tl.lane_rect(tl.lanes().index(t))
    return QPoint(round(tl.x_of(frame)), round(tl.line_y(lane, db)))


def test_curves_are_edited_by_hand(win):
    page, tl = win.audio, win.audio.tl
    t = win.project.audio_tracks()[0]
    assert tl.auto_hit(at(tl, t, 20, 0.0), True) is None          # hidden: nothing to hit
    page.set_show_curves(True)
    assert page.curves_key.isChecked()
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier, at(tl, t, 20, 0.0))
    t = win.project.audio_tracks()[0]
    assert automation.keys(t) == [(20, 0.0)]                       # a first point on the static level
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier, at(tl, t, 60, 0.0))
    t = win.project.audio_tracks()[0]
    p0, p1 = at(tl, t, 60, 0.0), at(tl, t, 60, -12.0)
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p0)
    QTest.mouseMove(tl, p1)
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p1)
    t = win.project.audio_tracks()[0]
    (f0, v0), (f1, v1) = automation.keys(t)
    assert f0 == 20 and v0 == 0.0 and f1 == 60 and v1 == pytest.approx(-12.0, abs=1.0)
    # a point can't pass its neighbour
    p2 = at(tl, t, 5, v1)
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(tl, t, 60, v1))
    QTest.mouseMove(tl, p2)
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p2)
    t = win.project.audio_tracks()[0]
    assert automation.keys(t)[1][0] == 21
    QTest.mouseDClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(tl, t, 20, 0.0))
    t = win.project.audio_tracks()[0]
    assert [k[0] for k in automation.keys(t)] == [21]
    win.undo()
    assert len(automation.keys(win.project.audio_tracks()[0])) == 2


def test_curves_paint(win):
    page, tl = win.audio, win.audio.tl
    tid = win.project.audio_tracks()[0].id
    win.edit(lambda p: p.track(tid).props.update(auto_fader=[[10, 0.0], [40, -20.0]]), "keys")
    page.set_show_curves(True)
    img = tl.grab().toImage()
    t = win.project.audio_tracks()[0]
    pt = at(tl, t, 40, -20.0)
    dpr = img.devicePixelRatio()
    c = img.pixelColor(round(pt.x() * dpr), round(pt.y() * dpr))
    assert c.red() > 200 and c.blue() < 80                         # the orange point drawn on the curve
