"""The edits themselves (no engine): overwrite, linked clips, trims within the source, blade, ripple delete,
dissolve handles, Undo / Redo and the project file."""
import json

import pytest

from pr7ve.project import EditError, History, Project

INFO = {"frames": 100, "width": 320, "height": 180, "video": True, "audio": True}


@pytest.fixture
def p():
    p = Project(320, 180)
    p.add_media("/m/bands.mp4", INFO)          # m1
    p.add_media("/m/red.mp4", dict(INFO, frames=60))    # m2
    return p


def spans(t):
    return [(c.media, c.start, c.src_in, c.src_out) for c in t.clips]


def test_place_links_picture_and_sound(p):
    v, a = p.place("m1", "v1", "a1", 10, 20, 49)
    assert (v.start, v.frames, v.end) == (10, 30, 40)
    assert v.link == a.link and v.link
    assert p.length == 40
    assert sorted(p.linked([v.id])) == sorted([v.id, a.id])


def test_overwrite_splits_what_lies_under(p):
    p.place("m1", "v1", "a1", 0)                       # 0..99
    p.place("m2", "v1", "a1", 30, 0, 29)               # 30 frames over the middle
    for t in (p.track("v1"), p.track("a1")):
        assert spans(t) == [("m1", 0, 0, 29), ("m2", 30, 0, 29), ("m1", 60, 60, 99)]
    head_v, _, tail_v = p.track("v1").clips
    head_a, _, tail_a = p.track("a1").clips
    assert head_v.link == head_a.link and tail_v.link == tail_a.link and head_v.link != tail_v.link
    assert sorted(p.linked([tail_v.id])) == sorted([tail_v.id, tail_a.id])


def test_place_outside_the_source_is_refused(p):
    with pytest.raises(EditError):
        p.place("m2", "v1", "a1", 0, 50, 70)


def test_move_takes_the_linked_sound_and_overwrites(p):
    v1, a1 = p.place("m1", "v1", "a1", 0, 0, 19)       # 0..19
    v2, a2 = p.place("m2", "v1", "a1", 30, 0, 19)      # 30..49
    p.move([v1.id], 25)                                  # 25..44: overwrites 30..44 of the red clip
    assert spans(p.track("v1")) == [("m1", 25, 0, 19), ("m2", 45, 15, 19)]
    assert spans(p.track("a1")) == spans(p.track("v1"))
    with pytest.raises(EditError):
        p.move([v1.id], -100)


def test_move_up_a_track(p):
    p.add_track("video")
    v, a = p.place("m1", "v1", "a1", 0, 0, 9)
    p.move([v.id], 0, track_delta=1)
    assert spans(p.track("v1")) == [] and spans(p.video_tracks()[1]) == [("m1", 0, 0, 9)]
    assert spans(p.track("a1")) == [("m1", 0, 0, 9)]


def test_trim_stops_at_the_source_and_the_neighbours(p):
    v1, _ = p.place("m1", "v1", "a1", 0, 10, 29)        # 0..19
    v2, _ = p.place("m2", "v1", "a1", 30, 10, 19)       # 30..39
    assert p.trim(v1.id, "out", 50) == 10               # up to the next clip
    assert (v1.end, v1.src_out) == (30, 39)
    assert p.trim(v2.id, "in", -50) == 0                # the clip before now ends where it starts
    assert p.trim(v2.id, "out", -100) == -9             # a clip keeps at least one frame
    assert v2.frames == 1
    a2 = [c for c in p.track("a1").clips if c.link == v2.link][0]
    assert (a2.start, a2.src_in, a2.src_out) == (v2.start, v2.src_in, v2.src_out)       # trimmed alike


def test_trim_in_into_free_space_and_ripple_out(p):
    v, a = p.place("m1", "v1", "a1", 50, 40, 59)
    assert p.trim(v.id, "in", -100) == -40              # source start
    assert (v.start, v.src_in) == (10, 0)
    w, _ = p.place("m2", "v1", "a1", 70, 0, 9)
    assert p.trim(v.id, "out", 30, ripple=True) == 30   # ripple: the next clip moves along
    assert w.start == 100 and v.end == 100


def test_blade_splits_linked_pairs(p):
    v, a = p.place("m1", "v1", "a1", 0, 0, 49)
    new = p.blade(20)
    assert len(new) == 2
    assert spans(p.track("v1")) == [("m1", 0, 0, 19), ("m1", 20, 20, 49)]
    rv = p.track("v1").clips[1]
    ra = p.track("a1").clips[1]
    assert rv.link == ra.link != v.link
    assert p.blade(20) == []                             # already a cut there


def test_ripple_delete_closes_the_gap(p):
    v1, _ = p.place("m1", "v1", "a1", 0, 0, 9)
    v2, _ = p.place("m2", "v1", "a1", 10, 0, 9)
    p.place("m1", "v1", "a1", 20, 50, 59)
    p.delete([v2.id], ripple=True)
    assert spans(p.track("v1")) == [("m1", 0, 0, 9), ("m1", 10, 50, 59)]
    assert spans(p.track("a1")) == spans(p.track("v1"))
    p.delete([v1.id])
    assert spans(p.track("v1")) == [("m1", 10, 50, 59)]


def test_dissolve_needs_handles(p):
    a, _ = p.place("m1", "v1", "a1", 0, 20, 49)
    b, _ = p.place("m1", "v1", "a1", 30, 60, 89)
    assert p.set_dissolve(b.id, 20) == 20               # 10 frames of spare source each side
    assert p.set_dissolve(b.id, 41) == 30               # limited by half of each clip (15 + 15)
    c, _ = p.place("m2", "v1", "a1", 60, 0, 29)         # starts at its source's first frame: no handle
    assert p.set_dissolve(c.id, 10) == 0
    with pytest.raises(EditError):
        p.set_dissolve(a.id, 10)                        # nothing before it
    with pytest.raises(EditError):
        p.set_dissolve(p.track("a1").clips[0].id, 10)   # sound has no dissolves here


def test_locked_track(p):
    p.track("a1").locked = True
    with pytest.raises(EditError):
        p.place("m1", "v1", "a1", 0)
    p.track("a1").locked = False
    v, _ = p.place("m1", "v1", "a1", 0, 0, 9)
    p.track("v1").locked = True
    with pytest.raises(EditError):
        p.delete([v.id])
    assert p.blade(5) == [p.track("a1").clips[1].id]   # the locked track isn't cut


def test_undo_redo_and_file(p, tmp_path):
    h = History(p)
    h.before()
    v, _ = p.place("m1", "v1", "a1", 0, 0, 9)
    h.before()
    p.set_props([v.id], zoom=0.5, lift=(0.1, 0.0, -0.1))
    assert v.get("zoom") == 0.5 and v.get("gamma") == (1.0, 1.0, 1.0)
    q = h.undo()
    assert q.find(v.id)[1].get("zoom") == 1.0
    q = h.undo()
    assert q.length == 0 and h.undo() is None
    q = h.redo()
    q = h.redo()
    assert q.find(v.id)[1].get("lift") == (0.1, 0.0, -0.1)
    path = tmp_path / "cut.pr7ve"
    q.save(path)
    assert json.loads(path.read_text())["pr7ve"] == 1 and not (tmp_path / "cut.pr7ve.part").exists()
    r = Project.load(path)
    assert r.to_dict() == q.to_dict()
    assert r.new_id("c") not in {c.id for t in r.tracks for c in t.clips}
