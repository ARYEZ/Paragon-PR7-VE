"""Waveform zoom (0.456.0, Fairlight's): quiet sound drawn taller on every timeline (Alt+Shift+wheel or View >
Waveform Zoom), clipped at the lane, the sound itself untouched; remembered."""
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent

from pr7ve import settings
from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.close()


def wheel(view, up=True):
    pos = QPointF(view.width() / 2, view.height() / 2)
    view.wheelEvent(QWheelEvent(pos, view.mapToGlobal(pos), QPoint(), QPoint(0, 120 if up else -120),
                                Qt.MouseButton.NoButton,
                                Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.ShiftModifier,
                                Qt.ScrollPhase.NoScrollPhase, False))


def test_zoom_steps_and_is_remembered(win):
    first = win.tl.first
    wheel(win.tl)
    assert win.wave_zoom == 2.0 and win.tl.wave_zoom == 2.0 and win.audio.tl.wave_zoom == 2.0
    assert win.tl.first == first                                 # the timeline didn't scroll or zoom
    win.acts["wavezoomin"].trigger()
    assert win.wave_zoom == 4.0 and settings.get_float("wave_zoom") == 4.0
    for _ in range(9):
        win.step_wave_zoom(1)
    assert win.wave_zoom == win.WAVE_ZOOMS[-1]
    wheel(win.audio.tl, up=False)
    assert win.wave_zoom == win.WAVE_ZOOMS[-2]
    win.acts["wavezoomreset"].trigger()
    assert win.wave_zoom == 1.0 and win.tl.wave_zoom == 1.0
    win.tl.grab(), win.audio.tl.grab()                           # both still paint


def test_taller_waves_are_drawn(win):
    win.show_page("AUDIO")
    win.set_wave_zoom(1.0)
    a = win.audio.tl.grab().toImage()
    win.set_wave_zoom(8.0)
    b = win.audio.tl.grab().toImage()
    assert a != b
    win.set_wave_zoom(1.0)


def test_rectified(win):
    from pr7ve.timeline_view import wave_foot, wave_top
    assert wave_top(50, 20, 0.25, True) == 60 and wave_foot(50, 20, 0.25, True) == 70        # twice as tall, from the foot
    assert (wave_top(50, 20, 0.25, False), wave_foot(50, 20, 0.25, False)) == (45, 55)
    assert wave_top(50, 20, 3.0, True) == 30                                                    # clipped at the lane
    win.show_page("AUDIO")
    a = win.audio.tl.grab().toImage()
    win.acts["rectified"].trigger()
    assert settings.get("wave_rectified") == "1" and win.tl.rectified and win.audio.tl.rectified
    assert win.audio.tl.grab().toImage() != a
    win.set_rectified(False)
    assert not win.audio.tl.rectified
