"""Resolve's split edits (0.322.0): the source viewer's Audio In / Out (Mark > Split Edit) put the sound on other
frames than the picture, still in sync: an Audio In before the In is a J cut (the sound leads), an Audio Out after
the Out an L cut (it runs on)."""
import pytest

from pr7ve import edits
from pr7ve.project import EditError, Project
from test_source_viewer_window import win  # noqa: F401 (the window fixture)


def project():
    p = Project(320, 180)
    p.add_media("/x/a.mp4", {"frames": 100, "video": True, "audio": True, "width": 320, "height": 180})   # m1
    p.add_media("/x/b.mp4", {"frames": 100, "video": True, "audio": True, "width": 320, "height": 180})   # m2
    return p


def placed(p, track):
    return [(c.media, c.start, c.src_in, c.src_out) for c in p.track(track).clips]


def test_a_j_cut_starts_the_sound_early():
    p = project()
    edits.overwrite(p, "m1", 0, source=(0, 49))                      # 50 frames of A
    made = edits.overwrite(p, "m2", 50, source=(20, 59))             # B from frame 20 at 50
    edits.split_sound(p, made, (10, None))                           # B's sound from frame 10
    assert placed(p, "v1") == [("m1", 0, 0, 49), ("m2", 50, 20, 59)]
    assert placed(p, "a1") == [("m1", 0, 0, 39), ("m2", 40, 10, 59)]   # A's sound gives way 10 frames early
    v = p.track("v1").clips[1]
    a = p.track("a1").clips[1]
    assert a.link == v.link and a.start - a.src_in == v.start - v.src_in   # still in sync


def test_an_l_cut_lets_the_sound_run_on():
    p2 = project()
    made = edits.overwrite(p2, "m1", 0, source=(0, 49))
    edits.split_sound(p2, made, (None, 64))
    assert placed(p2, "v1") == [("m1", 0, 0, 49)]
    assert placed(p2, "a1") == [("m1", 0, 0, 64)]


def test_refused_before_the_timeline_starts():
    p = project()
    made = edits.overwrite(p, "m1", 5, source=(20, 40))
    with pytest.raises(EditError):
        edits.split_sound(p, made, (0, None))                        # 20 frames early from frame 5
    with pytest.raises(EditError):
        edits.split_sound(p, made, (35, 30))                         # the Audio In after the Audio Out


def test_unset_marks_change_nothing():
    p = project()
    made = edits.overwrite(p, "m1", 0, source=(10, 30))
    edits.split_sound(p, made, (None, None))
    assert placed(p, "a1") == [("m1", 0, 10, 30)]


def test_the_window_marks_and_edits_a_j_cut(win):
    win.append_media("m2")                                           # the timeline: red, 60 frames, with sound
    win.pool.append.emit("m1")                                       # bands.mp4 in the source viewer
    win.seek(30)
    win.mark(0)
    win.seek(59)
    win.mark(1)
    win.seek(20)
    win.acts["markaudioin"].trigger()
    assert win.source["amarks"] == [20, None]
    win._tl_pos = 40
    win.edit_key("overwrite")
    v = [(c.media, c.start, c.src_in, c.src_out) for c in win.project.track("v1").clips]
    a = [(c.media, c.start, c.src_in, c.src_out) for c in win.project.track("a1").clips]
    assert ("m1", 40, 30, 59) in v
    assert ("m1", 30, 20, 59) in a and ("m2", 0, 0, 29) in a       # the sound leads by 10 frames
    win.undo()
    assert [c.media for c in win.project.track("a1").clips] == ["m2"]
    win.acts["clearaudiomarks"].trigger()
    assert win.source["amarks"] == [None, None]
