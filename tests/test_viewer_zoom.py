"""Resolve's viewer zoom in the real window (offscreen) on a real picture: the zoom menu (FIT, 10 % ... 400 %), frames
asked for at the zoomed size (never past the project's own pixels), Ctrl+scroll zooming about the pointer (the part of
the picture under it stays there), middle-drag panning that can't move the picture's edge into the panel, FIT back."""
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pr7ve.main_window import MainWindow
from pr7ve.project import Project

W, H = 640, 360
RED, ORANGE, PEARL = (220, 20, 40), (240, 120, 20), (235, 230, 225)


@pytest.fixture
def quarters(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    for x in range(W):
        for y in range(H):
            img.setPixelColor(x, y, QColor(*(PEARL if y >= H // 2 else (RED if x < W // 2 else ORANGE))))
    path = tmp_path / "quarters.png"
    assert img.save(str(path))
    return path


@pytest.fixture
def win(qapp, quarters):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    w.resize(1300, 850)
    w.show()
    w._load_project(Project(W, H, (25, 1)))
    w.import_media([quarters])
    w.append_media("m1")
    w.seek(3)
    QTest.qWait(200)
    yield w
    w.player.stop()
    w.close()


def seen(win, pos: QPointF):
    c = win.viewer.grab().toImage().pixelColor(int(pos.x()), int(pos.y()))
    return c.red(), c.green(), c.blue()


def near(rgb, want, tol=40):
    return all(abs(a - b) <= tol for a, b in zip(rgb, want))


def test_zoom_menu_and_frame_size(qapp, win):
    v = win.viewer
    fit = v.picture_rect()
    assert fit.width() <= v.width() and win.zoom_combo.currentText() == "FIT"
    i = win.zoom_combo.findText("100%")
    win.zoom_combo.setCurrentIndex(i)
    win.zoom_combo.activated.emit(i)
    qapp.processEvents()
    assert v.zoom == 1.0 and v.picture_rect().width() == W / v.devicePixelRatioF()
    win.player.show_current()
    qapp.processEvents()
    assert v.image.width() == W                               # the project's own pixels
    v.set_zoom(4.0)
    win.player.show_current()
    qapp.processEvents()
    assert v.image.width() == W                               # past 100 %: still the project's pixels, scaled up
    assert win.zoom_combo.currentText() == "400%"
    v.set_zoom(None)
    win.player.show_current()
    qapp.processEvents()
    assert v.picture_rect() == fit and win.zoom_combo.currentText() == "FIT"
    assert abs(v.image.width() - fit.width() * v.devicePixelRatioF()) <= 2


def test_ctrl_wheel_zooms_about_the_pointer_and_pan_is_clamped(qapp, win):
    v = win.viewer
    r = v.picture_rect()
    at = QPointF(r.left() + r.width() * 0.2, r.top() + r.height() * 0.2)     # inside the red quarter
    for _ in range(4):
        ev = QWheelEvent(at, v.mapToGlobal(at), QPoint(0, 0), QPoint(0, 120), Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.ControlModifier, Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(v, ev)
    qapp.processEvents()
    assert v.zoom is not None and v.zoom > v.fit_zoom()
    win.player.show_current()
    qapp.processEvents()
    assert near(seen(win, at), RED)                           # the point under the pointer stayed red
    z = v.zoom
    ev = QWheelEvent(at, v.mapToGlobal(at), QPoint(0, 0), QPoint(0, -120), Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.ControlModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(v, ev)
    assert v.zoom < z
    v.set_zoom(3.0)
    centre = QPoint(v.width() // 2, v.height() // 2)
    QTest.mousePress(v, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, centre)
    QTest.mouseMove(v, centre + QPoint(5000, 5000))
    QTest.mouseRelease(v, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, centre + QPoint(5000, 5000))
    r = v.picture_rect()
    assert r.left() <= 0.5 and r.top() <= 0.5                 # dragged as far as it goes: the top-left corner
    assert abs(r.left()) < 1 and abs(r.top()) < 1
    win.player.show_current()
    qapp.processEvents()
    assert near(seen(win, QPointF(20, 20)), RED)
    v.set_zoom(0.1)                                           # smaller than the panel: centred
    assert v.pan == QPointF(0, 0)
