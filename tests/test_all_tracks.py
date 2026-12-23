"""Lock / hide every track of a kind (0.417.0): edits.set_all_tracks, the track menu's All ... Tracks, and Alt+click
on a head's lock / eye in the real timeline (one Undo step each)."""
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import edits
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project


def made():
    p = Project()
    p.add_media("/x/a.mov", {"frames": 100, "width": 320, "height": 180, "video": True, "audio": True})
    p.add_track("video")
    p.add_track("audio")
    p.place("m1", "v1", "a1", 0, 0, 49)
    return p


def test_every_track_of_a_kind():
    p = made()
    assert edits.set_all_tracks(p, "video", "locked", True) == 2
    assert all(t.locked for t in p.video_tracks()) and not any(t.locked for t in p.audio_tracks())
    assert edits.set_all_tracks(p, "video", "locked", True) == 0
    assert edits.set_all_tracks(p, "audio", "hidden", True) == 2
    with pytest.raises(EditError):
        edits.set_all_tracks(p, "video", "name", True)


@pytest.fixture
def win(qapp):
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w._load_project(made())
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def test_menu_and_alt_click(win, qapp):
    v1 = win.project.video_tracks()[0]
    steps = len(win.history.undo_stack)
    win.track_action(v1.id, "all_lock")
    assert all(t.locked for t in win.project.video_tracks()) and len(win.history.undo_stack) == steps + 1
    win.undo()
    assert not any(t.locked for t in win.project.video_tracks())

    tl = win.tl
    t = win.project.audio_tracks()[0]
    lane = tl.lane_rect(tl.lanes().index(t))
    head_right = 4 + tl.HEAD - 10
    eye = QPoint(int(head_right - 48 + 9), int(lane.center().y()))
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier, eye)
    qapp.processEvents()
    assert all(a.hidden for a in win.project.audio_tracks()) and not any(v.hidden for v in win.project.video_tracks())
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, eye)
    qapp.processEvents()
    assert [a.hidden for a in win.project.audio_tracks()] == [a.id != t.id for a in win.project.audio_tracks()]
