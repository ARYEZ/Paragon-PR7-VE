"""Snapping reaches clip markers (Detect Beats' markers among them), as Resolve's snapping does: a clip dragged near
a beat marker lands on it; a dragged clip's own markers don't pull it; markers trimmed out of view aren't targets."""
import pytest

from pr7ve import clipmarkers
from pr7ve.main_window import MainWindow
from pr7ve.timeline_view import SNAP_PX


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.answers["say"] = lambda kind, text: None
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def video(win):
    return win.project.video_tracks()[0].clips[0]


def test_clip_markers_are_snap_points(win):
    c = video(win)
    win.edit(lambda p: clipmarkers.add(p, [c.id], 12), "Marker")
    tl = win.tl
    tl.snapping = True
    assert 12 in tl.snap_points()
    assert 12 not in tl.snap_points(skip={c.id})       # a dragged clip's own markers don't pull it
    tl.ppf = SNAP_PX / 4                                # four frames are within reach
    assert tl.snap(14) == 12


def test_markers_trimmed_away_are_not_points(win):
    c = video(win)
    win.edit(lambda p: clipmarkers.add(p, [c.id], 30), "Marker")
    win.edit(lambda p: p.trim(c.id, "out", 25 - c.end), "Trim")
    assert video(win).end == 25
    assert 30 not in win.tl.snap_points()
