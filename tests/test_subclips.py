"""Subclips (Resolve's Make Subclip, Alt+B): a part of a file kept in the media pool; every way into the timeline
places the parent file's frames, checked in the built timeline; the source viewer opens it with its In / Out."""
import pytest
from conftest import band, close_to
from test_edits_window import choose

from pr7ve import build, edits, subclips
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red"):
        p.add_media(media[key], build.probe(eng, media[key]))
    return p                                              # m1 bands (100 f, sound), m2 red (60 f, sound)


def test_make_and_resolve(proj):
    s = subclips.make(proj, "m1", 30, 49)
    assert (s.kind, s.parent, s.sub_in, s.frames) == ("subclip", "m1", 30, 20)
    assert s.name == proj.media["m1"].name + ".sub"
    assert s in proj.pool_items()
    assert subclips.make(proj, "m1", 0, 9).name.endswith(".sub2")
    assert subclips.resolve(proj, s.id) == ("m1", (30, 49))
    assert subclips.resolve(proj, s.id, (5, 100)) == ("m1", (35, 49))          # marks inside it, kept inside it
    assert subclips.resolve(proj, "m2", (1, 2)) == ("m2", (1, 2))
    with pytest.raises(EditError, match="inside"):
        subclips.make(proj, "m1", 90, 120)
    with pytest.raises(EditError, match="media files"):
        subclips.make(proj, s.id, 0, 3)
    q = Project.from_dict(proj.to_dict())                                      # saved and read back
    assert (q.media[s.id].parent, q.media[s.id].sub_in) == ("m1", 30)


def test_placed_subclip_plays_the_parent_frames(eng, proj):
    s = subclips.make(proj, "m1", 30, 49)
    mid, source = subclips.resolve(proj, s.id)
    edits.overwrite(proj, mid, 0, source=source)
    c = proj.video_tracks()[0].clips[0]
    assert (c.media, c.src_in, c.src_out) == ("m1", 30, 49)
    pic = build.Timeline(eng, proj).producer
    assert close_to(pic.picture(0).pixel(160, 90), band(30))
    assert close_to(pic.picture(15).pixel(160, 90), band(45))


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
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def test_window_alt_b_double_click_append_and_edit_keys(qapp, win):
    win.acts["makesubclip"].trigger()
    assert "source viewer" in win.said[-1][1]
    win.pool_open("m1")
    assert win.viewing == "source"
    win.source["marks"] = [20, 39]
    assert win.acts["makesubclip"].shortcut().toString() == "Alt+B"
    win.acts["makesubclip"].trigger()
    s = [m for m in win.project.media.values() if m.kind == "subclip"][0]
    assert (s.parent, s.sub_in, s.frames) == ("m1", 20, 20)
    win.acts["undo"].trigger()
    assert not any(m.kind == "subclip" for m in win.project.media.values())
    win.acts["redo"].trigger()
    s = [m for m in win.project.media.values() if m.kind == "subclip"][0]
    win.show_viewer("timeline")
    win._drop_source()
    win.pool_open(s.id)                                       # opens the file with the subclip's In / Out
    assert win.source["media"] == "m1" and win.source["marks"] == [20, 39]
    win._drop_source()
    choose(win, s.id)
    assert [m.id for m in win.pool.selected()] == [s.id]
    win.append_selected()                                     # Shift+F12 from the pool
    c = win.project.video_tracks()[0].clips[-1]
    assert (c.media, c.src_in, c.src_out, c.start) == ("m1", 20, 39, 0)
    win.player.seek(20)
    win.edit_key("overwrite")                                 # F10 with the subclip chosen in the pool
    c = win.project.video_tracks()[0].clips[-1]
    assert (c.media, c.src_in, c.src_out, c.start) == ("m1", 20, 39, 20)
