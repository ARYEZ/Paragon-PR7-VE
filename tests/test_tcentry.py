"""Typing a timecode (Resolve's): the number pad starts an entry in the viewer's timecode field; absolute entries
fill from the right and keep the current timecode's higher fields, + / - move the playhead, or the chosen clips."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from pr7ve import tcentry
from pr7ve.main_window import MainWindow


def test_parse():
    at = (2 * 60 + 40) * 25 + 3                                   # 00:02:40:03
    assert tcentry.parse("1000", 25, 0) == ("seek", 250)
    assert tcentry.parse("1500", 25, at) == ("seek", (2 * 60 + 15) * 25)   # minutes kept from the playhead
    assert tcentry.parse("01:00:10:00", 25, at) == ("seek", (3600 + 10) * 25)
    assert tcentry.parse("10..", 25, 0) == ("seek", 10 * 60 * 25)
    assert tcentry.parse("+15", 25, at) == ("move", 15)
    assert tcentry.parse("-1.", 25, at) == ("move", -25)
    assert tcentry.parse("+1:00", 30, 0) == ("move", 30)
    for bad in ("", "+", "abc", "1:2:3:4:5", "123456789"):
        assert tcentry.parse(bad, 25, 0) is None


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
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def test_window_typing_a_timecode(qapp, win):
    rate = round(win.project.rate)
    win.tl.selected = set()
    win.seek(0)                                                   # a short entry keeps the playhead's seconds
    win.acts["tcnum2"].trigger()                                  # the number pad's 2 starts it
    assert win.tc_entry.isVisible() and win.tc_entry.text() == "2"
    QTest.keyClicks(win.tc_entry, "0")
    QTest.keyClick(win.tc_entry, Qt.Key.Key_Return)
    assert win.player.position == 20 and not win.tc_entry.isVisible()
    win.acts["tcnum+"].trigger()
    QTest.keyClicks(win.tc_entry, "1.")
    QTest.keyClick(win.tc_entry, Qt.Key.Key_Return)
    assert win.player.position == 20 + rate
    win.acts["tcnum5"].trigger()
    QTest.keyClick(win.tc_entry, Qt.Key.Key_Escape)               # Esc gives up
    assert not win.tc_entry.isVisible() and win.player.position == 20 + rate
    clip = win.project.video_tracks()[0].clips[0]
    win.tl.selected = {clip.id}
    win.goto_timecode("+10")                                      # clips chosen: they move
    assert win.project.find(clip.id)[1].start == 10
    assert win.project.audio_tracks()[0].clips[0].start == 10     # its sound too (chosen with linked selection)
    win.acts["undo"].trigger()
    assert win.project.find(clip.id)[1].start == 0
    win.goto_timecode("zz")
    assert "Type a timecode" in win.said[-1][1]
