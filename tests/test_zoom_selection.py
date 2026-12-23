"""Zoom to Selection (0.461.0, Fairlight's): the chosen clips, else In..Out, fill the timeline's width."""
import pytest

from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.answers["unsaved"] = "discard"
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    w.append_media("m1")
    w.resize(1400, 900)
    w.show()
    qapp.processEvents()
    yield w
    w.close()


def visible(tl):
    return tl.first, tl.first + tl.visible_frames()


def test_zooms_to_chosen_clip(win):
    tl = win.tl
    tl.fit()
    second = win.project.video_tracks()[0].clips[1]
    tl.selected = {second.id}
    assert win.zoom_to_selection()
    a, b = visible(tl)
    assert a <= second.start and b >= second.end - 1
    assert (b - a) < (second.end - second.start) * 1.3          # the clip fills most of it
    assert tl.x_of(second.start) >= tl.HEAD


def test_marks_then_nothing(win):
    tl = win.tl
    tl.selected = set()
    win.marks = [10, 30]
    assert win.zoom_to_selection()
    a, b = visible(tl)
    assert a <= 10 and b >= 30 and b - a < 40
    win.marks = [None, None]
    win.answers["say"] = lambda kind, text: None
    assert not win.zoom_to_selection()
    assert win.said[-1][0] == "info"
