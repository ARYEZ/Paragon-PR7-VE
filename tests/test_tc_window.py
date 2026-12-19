"""Resolve's Workspace > Timecode Window (0.295.0): the playhead's timecode in large digits, following the timeline
(with its start timecode) and the source viewer; closing it unticks the menu item."""
import pytest

from pr7ve import starttc
from pr7ve.main_window import MainWindow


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
    if w.tc_window is not None:
        w.tc_window.close()
    w.close()


def test_follows_the_timeline(win, qapp):
    win.acts["tcwindow"].trigger()
    tw = win.tc_window
    assert tw.isVisible() and win.acts["tcwindow"].isChecked()
    win.seek(37)
    qapp.processEvents()
    assert tw.text() == win.tc.text() == starttc.at(win.project, 37)
    assert tw.side.text().startswith("TIMELINE")
    win.project.start_tc = 25 * 3600                      # 01:00:00:00 at the timeline's first frame
    win.seek(5)
    qapp.processEvents()
    assert tw.text().startswith("01:00:00")


def test_follows_the_source_viewer(win, qapp):
    win.acts["tcwindow"].trigger()
    assert win.load_source("m1")
    win.seek(12)
    qapp.processEvents()
    tw = win.tc_window
    assert tw.side.text().startswith("SOURCE") and "bands" in tw.side.text()
    assert tw.text() == win.tc.text()


def test_digits_grow_with_the_window_and_closing_unticks(win, qapp):
    win.acts["tcwindow"].trigger()
    tw = win.tc_window
    small = tw.digits.font().pixelSize()
    tw.resize(1000, 380)
    qapp.processEvents()
    assert tw.digits.font().pixelSize() > small
    win.acts["tcwindow"].trigger()                        # again: closes
    qapp.processEvents()
    assert not tw.isVisible() and not win.acts["tcwindow"].isChecked()
    win.seek(20)                                          # a hidden window isn't updated (no work while closed)
    qapp.processEvents()
    assert tw.text() != win.tc.text()
