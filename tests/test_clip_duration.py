"""Change Clip Duration (Ctrl+D on the EDIT page, as Resolve): the clip and its linked sound get the new length,
Ripple Sequence moves what follows on every track, without it the next clip or the source's end stops it; Ctrl+D on
the COLOR page still switches the current node; the dialog's answer is one Undo step, checked in the built timeline."""
import pytest
from conftest import band, close_to

from pr7ve import build, edits
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

RED = (255, 0, 0)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))
    return p                                              # m1 bands (100 f, sound), m2 red (60 f, sound), m3 blue (60 f)


def layout(p, kind="video"):
    return [[(c.media, c.start, c.src_in, c.frames) for c in t.clips] for t in p.tracks if t.kind == kind]


def two_clips(p):
    edits.overwrite(p, "m1", 0, source=(0, 29))          # bands 0..29, red 30..59 (both with sound)
    edits.overwrite(p, "m2", 30, source=(0, 29))
    v = p.video_tracks()[0]
    return v.clips[0].id, v.clips[1].id


def test_ripple_lengthens_and_moves_what_follows(eng, proj):
    bands, red = two_clips(proj)
    got = edits.change_duration(proj, [bands], 50, ripple=True)
    assert got == {bands: 50}
    assert layout(proj)[0] == [("m1", 0, 0, 50), ("m2", 50, 0, 30)]
    assert layout(proj, "audio")[0] == [("m1", 0, 0, 50), ("m2", 50, 0, 30)]       # the sound kept in sync
    pic = build.Timeline(eng, proj).producer
    assert close_to(pic.picture(45).pixel(160, 90), band(45))                       # bands play on to 49
    assert close_to(pic.picture(55).pixel(160, 90), RED)


def test_without_ripple_shortening_leaves_a_gap_and_lengthening_stops_at_the_next_clip(proj):
    bands, red = two_clips(proj)
    edits.change_duration(proj, [bands], 20, ripple=False)
    assert layout(proj)[0] == [("m1", 0, 0, 20), ("m2", 30, 0, 30)]                 # a 10-frame gap, red stays
    got = edits.change_duration(proj, [bands], 45, ripple=False)
    assert got == {bands: 30}                                                        # red is in the way
    assert layout(proj)[0] == [("m1", 0, 0, 30), ("m2", 30, 0, 30)]


def test_the_source_end_and_bad_lengths(proj):
    bands, red = two_clips(proj)
    got = edits.change_duration(proj, [red], 500, ripple=True)
    assert got == {red: 60}                                                          # red has 60 frames
    with pytest.raises(EditError, match="at least one frame"):
        edits.change_duration(proj, [red], 0, ripple=True)


def test_a_linked_pair_changes_once(proj):
    bands, red = two_clips(proj)
    sound = proj.audio_tracks()[0].clips[0].id
    got = edits.change_duration(proj, [bands, sound], 40, ripple=True)             # both halves chosen: one change
    assert got == {bands: 40}
    assert layout(proj)[0][0] == ("m1", 0, 0, 40)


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
    w.import_media([str(media["bands"]), str(media["red"])])
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def test_window_ctrl_d_is_one_undo_step_and_colour_keeps_its_node_key(qapp, win):
    win.append_media("m1")
    win.append_media("m2")
    v = win.project.video_tracks()[0]
    first = v.clips[0]
    assert win.acts["togglenode"].shortcut().toString() == "Ctrl+D"
    win.tl.selected = set()
    win.acts["togglenode"].trigger()
    assert "Choose the clips" in win.said[-1][1]
    asked = []
    win.answers["clip_duration"] = lambda pl: asked.append(pl) or {"frames": 40, "ripple": True}
    win.tl.selected = {first.id}
    win.acts["togglenode"].trigger()
    assert asked[0]["frames"] == 100
    v = win.project.video_tracks()[0]
    assert [(c.start, c.frames) for c in v.clips] == [(0, 40), (40, 60)]
    win.acts["undo"].trigger()
    v = win.project.video_tracks()[0]
    assert [(c.start, c.frames) for c in v.clips] == [(0, 100), (100, 60)]
    win.answers["clip_duration"] = {"frames": 300, "ripple": False}                # red is in the way
    win.tl.selected = {v.clips[0].id}
    win.acts["clipduration"].trigger()
    assert "couldn't reach that length" in win.said[-1][1]
    win.show_page("COLOR")
    qapp.processEvents()
    calls = []
    win.color.toggle_node = lambda: calls.append(1)
    win.acts["togglenode"].trigger()
    assert calls == [1]                                                              # COLOR: the node key, as before
