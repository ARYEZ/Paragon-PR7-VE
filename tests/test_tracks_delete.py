"""Delete Track, Delete Empty Tracks (a track head's right-click menu, Timeline menu) and Mark Selection (Shift+A), as
in Resolve: clips go with their track, links left with one clip end, names are renumbered, one video and one audio
track always stay, locked tracks are refused; the built timeline plays what's left."""
import pytest
from conftest import band, close_to

from pr7ve import build, edits
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

BLUE = (0, 0, 255)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))
    return p                                              # m1 bands (100 f, sound), m2 red (60 f, sound), m3 blue (60 f)


def test_delete_track_takes_its_clips_and_renumbers(eng, proj):
    edits.overwrite(proj, "m1", 0, source=(0, 29))                      # bands on V1 + A1
    v2 = proj.add_track("video")
    v3 = proj.add_track("video")
    proj.place("m3", v3.id, None, 0, 0, 29)                             # blue on V3 covers the bands
    assert close_to(build.Timeline(eng, proj).producer.picture(5).pixel(160, 90), BLUE)
    assert edits.delete_tracks(proj, [v3.id]) == 1
    assert [t.name for t in proj.tracks if t.kind == "video"] == ["V1", "V2"]
    assert close_to(build.Timeline(eng, proj).producer.picture(5).pixel(160, 90), band(5))
    edits.delete_tracks(proj, [proj.tracks[0].id])                      # V1: V2 becomes V1
    v = proj.video_tracks()
    assert [(t.id, t.name) for t in v] == [(v2.id, "V1")]
    sound = proj.audio_tracks()[0].clips[0]
    assert sound.link is None                                           # its picture went with V1


def test_keeps_one_of_each_and_refuses_locked(proj):
    a2 = proj.add_track("audio")
    with pytest.raises(EditError, match="at least one video"):
        edits.delete_tracks(proj, [proj.video_tracks()[0].id])
    a2.locked = True
    with pytest.raises(EditError, match="locked"):
        edits.delete_tracks(proj, [a2.id])


def test_empty_tracks(proj):
    edits.overwrite(proj, "m3", 0, source=(0, 9))                       # blue on V1 (no sound: A1 empty)
    v2, a2 = proj.add_track("video"), proj.add_track("audio")
    s1 = proj.add_track("subtitle")
    empties = edits.empty_tracks(proj)
    assert set(empties) == {v2.id, a2.id, s1.id}                         # A1 stays: it's the last audio track
    edits.delete_tracks(proj, empties)
    assert sorted(t.name for t in proj.tracks) == ["A1", "V1"]


def test_selection_marks(proj):
    edits.overwrite(proj, "m1", 0, source=(0, 29))
    edits.overwrite(proj, "m2", 50, source=(0, 9))
    ids = [c.id for c in proj.video_tracks()[0].clips]
    assert edits.selection_marks(proj, ids) == (0, 59)
    with pytest.raises(EditError, match="Choose the clips"):
        edits.selection_marks(proj, [])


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
    w.import_media([str(media["bands"]), str(media["blue"])])
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def test_window_track_menu_delete_empty_and_shift_a(qapp, win):
    win.append_media("m1")
    win.project.add_track("video")
    v3 = win.project.add_track("video")
    win.project.place("m2", v3.id, None, 10, 0, 9)
    win._rebuild()
    blue = v3.clips[0].id
    win.tl.selected = {blue}
    win.answers["track_menu"] = "delete"
    win.track_menu(v3.id, None)
    assert [t.name for t in win.project.video_tracks()] == ["V1", "V2"]
    assert blue not in win.tl.selected
    win.acts["undo"].trigger()
    assert len(win.project.video_tracks()) == 3
    win.acts["deleteemptytracks"].trigger()                              # V2 is empty
    assert [t.name for t in win.project.video_tracks()] == ["V1", "V2"]
    assert win.project.video_tracks()[1].clips[0].media == "m2"
    win.acts["deleteemptytracks"].trigger()
    assert "no empty tracks" in win.said[-1][1]
    first = win.project.video_tracks()[0].clips[0].id
    win.tl.selected = {first, win.project.video_tracks()[1].clips[0].id}
    assert win.acts["markselection"].shortcut().toString() == "Shift+A"
    win.acts["markselection"].trigger()
    assert win.marks == [0, 99]
