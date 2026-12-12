"""The volume overlay on the EDIT timeline's sound clips (Resolve's): the line sits at the clip's level, dragging it
changes the level by what the line moved (one Undo step) and the sound really plays at it; points all move together;
a press off the line still moves the clip; the AUDIO page's timeline keeps its own line."""
import array

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import audio
from pr7ve.main_window import MainWindow
from pr7ve.player import CHANNELS, RATE
from pr7ve.timeline_view import VOL_BOTTOM, VOL_TOP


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
    w.import_media([str(media["bands"])])                       # m1: 100 frames, 440 Hz tone
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def peak_at(win, frame):
    _pic, snd = win.player.producer.frame(frame, 64, 36, frequency=RATE, channels=CHANNELS)
    return max(abs(v) for v in array.array("h", snd.s16))


def sound_clip(win):
    tl = win.tl
    tl.snapping = False
    tl.tool = "select"
    a = win.project.audio_tracks()[0]
    c = a.clips[0]
    body = tl.volume_body(tl.clip_rect(tl.lanes().index(a), c))
    return tl, a, c, body


def drag(tl, start, to):
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    QTest.mouseMove(tl, to)
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, to)


def test_dragging_the_line_down_lowers_the_clip_and_its_sound(qapp, win):
    tl, a, c, body = sound_clip(win)
    assert body is not None
    x = int(body.left() + body.width() / 2)
    y = tl.volume_y(body, 0.0)
    assert tl.volume_hit(QPoint(x, round(y)).toPointF()) is c
    before = peak_at(win, 40)
    px = 12
    drag(tl, QPoint(x, round(y)), QPoint(x, round(y) + px))
    c = win.project.audio_tracks()[0].clips[0]
    want = -px * (VOL_TOP - VOL_BOTTOM) / body.height()
    assert abs(float(c.get("volume")) - want) <= 0.6 and c.start == 0          # quieter, not moved
    ratio = peak_at(win, 40) / before
    assert abs(ratio - audio.lin(float(c.get("volume")))) < 0.06               # what plays is that level
    win.acts["undo"].trigger()                                                 # one Undo step
    assert float(win.project.audio_tracks()[0].clips[0].get("volume")) == 0.0
    tl.grab()


def test_points_move_together_and_off_the_line_moves_the_clip(qapp, win):
    tl, a, c, body = sound_clip(win)
    win.project.set_props([c.id], points=((5, -6.0), (25, 0.0)))
    win._rebuild()
    tl, a, c, body = sound_clip(win)
    x = int(body.left() + 40 * tl.ppf)                                         # past the last point: 0 dB
    y = round(tl.volume_y(body, 0.0))
    drag(tl, QPoint(x, y), QPoint(x, y - 3))                                   # a few dB: under the +12 ceiling
    pts = win.project.audio_tracks()[0].clips[0].get("points")
    up = 3 * (VOL_TOP - VOL_BOTTOM) / body.height()
    assert abs(pts[0][1] - (-6.0 + up)) <= 0.6 and abs(pts[1][1] - up) <= 0.6  # both, by the same amount
    y_off = round(tl.volume_y(body, -40.0))                                    # well below the line: a move
    assert tl.volume_hit(QPoint(x, y_off).toPointF()) is None
    drag(tl, QPoint(x, y_off), QPoint(x + int(round(10 * tl.ppf)), y_off))
    assert win.project.audio_tracks()[0].clips[0].start > 0


def test_the_audio_page_keeps_its_own_line(qapp, win):
    atl = win.audio.tl
    assert atl.VOLUME_LINE is False
    a = win.project.audio_tracks()[0]
    r = atl.clip_rect(atl.lanes().index(a), a.clips[0])
    assert atl.volume_body(r) is None and atl.volume_hit(r.center()) is None
