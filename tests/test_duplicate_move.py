"""Alt+drag (Resolve): the originals stay, copies (picture and sound, new ids and links) land where the drag ends."""
import pytest

from pr7ve import edits
from pr7ve.edits import EditError
from pr7ve.project import Media, Project


@pytest.fixture
def p():
    p = Project()
    p.media["m1"] = Media("m1", "/x/a.mov", "a.mov", 100)
    v, a = p.video_tracks()[0], p.audio_tracks()[0]
    p.place("m1", v.id, a.id, 0, 10, 39)                     # 30 frames at 0
    p.add_track("video")
    return p


def test_copies_land_later_and_the_originals_stay(p):
    v, a = p.video_tracks()[0], p.audio_tracks()[0]
    orig = v.clips[0]
    made = edits.duplicate_move(p, [orig.id], 50)
    assert len(made) == 2 and orig.id not in made
    assert [(c.start, c.src_in, c.src_out) for c in v.clips] == [(0, 10, 39), (50, 10, 39)]
    assert [(c.start, c.src_in) for c in a.clips] == [(0, 10), (50, 10)]
    nv, na = v.clips[1], a.clips[1]
    assert nv.link == na.link and nv.link != orig.link       # the copies are linked to each other only


def test_copy_onto_another_track_and_over_a_clip(p):
    v1, v2 = p.video_tracks()
    orig = v1.clips[0]
    edits.duplicate_move(p, [orig.id], 0, 1)                 # straight up onto V2
    assert [(c.start, c.end) for c in v2.clips] == [(0, 30)] and len(v1.clips) == 1
    edits.duplicate_move(p, [orig.id], 20)                   # lands over the original's tail: overwrites it
    assert [(c.start, c.end) for c in v1.clips] == [(0, 20), (20, 50)]


def test_refusals_leave_nothing(p):
    v = p.video_tracks()[0]
    with pytest.raises(EditError):
        edits.duplicate_move(p, [v.clips[0].id], 0)
    with pytest.raises(EditError):
        edits.duplicate_move(p, [v.clips[0].id], -5)
    assert len(v.clips) == 1 and len(p.audio_tracks()[0].clips) == 1
