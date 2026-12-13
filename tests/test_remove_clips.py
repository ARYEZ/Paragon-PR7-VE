"""Remove Clips / Remove Unused Clips (Resolve's media pool): media leave the project with every clip that uses them,
subclips go with their file, files on disk stay, Undo brings everything back."""
import os

import pytest

from pr7ve import compound, poolclean, subclips
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Media, Project


def project():
    p = Project()
    for i in ("m1", "m2", "m3"):
        p.media[i] = Media(i, f"/x/{i}.mov", f"{i}.mov", 100)
    return p


def media_in_clips(p):
    return {c.media for t in p.tracks for c in t.clips}


def test_remove_takes_the_clips_and_subclips():
    p = project()
    a = p.place("m1", "v1", "a1", 0, 0, 49)
    p.place("m2", "v1", "a1", 50, 0, 49)
    sub = subclips.make(p, "m1", 10, 30)
    p.place(sub.id, "v1", "a1", 100, 0, 9)
    assert poolclean.clips_using(p, poolclean.check(p, ["m1"])) == 4
    assert poolclean.remove(p, ["m1"]) == (2, 4)                      # the file and its subclip; 2 + 2 clips
    assert "m1" not in p.media and sub.id not in p.media
    assert media_in_clips(p) == {"m2"}
    assert all(c.link for t in p.tracks for c in t.clips)             # m2's link is intact
    assert a                                                          # (placed)


def test_remove_reaches_compound_insides_and_other_timelines():
    p = project()
    p.place("m1", "v1", None, 0, 0, 49)
    p.place("m2", "v1", None, 50, 0, 49)
    (cc,) = compound.make(p, [p.video_tracks()[0].clips[0].id])
    assert poolclean.remove(p, ["m1"]) == (1, 1)
    inside = p.compounds[cc.media]["tracks"]
    assert all(c["media"] != "m1" for t in inside for c in t["clips"])
    assert poolclean.remove(p, [cc.media]) == (1, 1)                  # the compound clip and its use
    assert cc.media not in p.compounds


def test_refusals():
    p = project()
    with pytest.raises(EditError):
        poolclean.check(p, [])
    with pytest.raises(EditError):
        poolclean.check(p, ["t1"])                                    # a timeline: Delete Timeline does that
    with pytest.raises(EditError):
        poolclean.check(p, ["nope"])


def test_unused_keeps_files_whose_subclips_are_used():
    p = project()
    p.place("m2", "v1", None, 0, 0, 49)
    sub = subclips.make(p, "m3", 0, 20)
    p.place(sub.id, "v1", None, 60, 0, 9)
    assert poolclean.unused(p) == ["m1"]                              # m3 stays: its subclip is used


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.analyser.sync = True
    w.sync = True
    w.answers["unsaved"] = "discard"
    w.import_media([str(media["bands"]), str(media["red"])])
    yield w
    w.close()


def test_window_remove_asks_when_used_and_undoes(win, media):
    win.append_media("m1")
    assert win.project.video_tracks()[0].clips
    win.answers["remove_used"] = False                                # cancelled: nothing happens
    assert not win.remove_media(["m1"])
    assert "m1" in win.project.media
    win.answers["remove_used"] = True
    assert win.remove_media(["m1"])
    assert "m1" not in win.project.media and not win.project.video_tracks()[0].clips
    assert os.path.exists(media["bands"])                              # the file stays on disk
    win.acts["undo"].trigger()
    assert "m1" in win.project.media and win.project.video_tracks()[0].clips


def test_window_remove_unused(win):
    win.answers["say"] = lambda *a: None
    ids = [m.id for m in win.project.pool_items() if m.kind == "file"]
    win.append_media(ids[0])
    win.answers["remove_unused"] = True
    others = ids[1:]
    if not others:
        assert not win.remove_unused()                                # everything is used: said, not removed
        assert win.said[-1][0] == "info"
        return
    assert win.remove_unused()
    assert [m.id for m in win.project.pool_items() if m.kind == "file"] == ids[:1]


def test_timeline_is_refused_in_the_window(win):
    win.answers["say"] = lambda *a: None
    assert not win.remove_media(["t1"])
    assert win.said[-1][0] == "warning" and "t1" in win.project.media
