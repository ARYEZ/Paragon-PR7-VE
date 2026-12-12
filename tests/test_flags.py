"""Clip flags (Resolve's Mark > Add Flag): several per clip, on the whole linked group, carried by edits and the file."""
import pytest

from pr7ve import flags
from pr7ve.edits import EditError
from pr7ve.project import Media, Project


@pytest.fixture
def p():
    p = Project()
    p.media["m1"] = Media("m1", "/x/a.mov", "a.mov", 100)
    v, a = p.video_tracks()[0], p.audio_tracks()[0]
    p.place("m1", v.id, a.id, 0, 0, 49)
    p.place("m1", v.id, a.id, 50, 0, 49)
    return p


def clips(p):
    return [c for t in p.tracks for c in t.clips]


def test_a_flag_goes_on_the_linked_group_and_switches_off(p):
    first = p.video_tracks()[0].clips[0]
    assert flags.toggle(p, [first.id], "orange") is True
    group = [c for c in clips(p) if c.link == first.link]
    assert len(group) == 2 and all(flags.of(c) == ["orange"] for c in group)
    assert flags.toggle(p, [first.id], "red") is True
    assert flags.of(first) == ["red", "orange"]                      # COLORS' order, several at once
    assert flags.toggle(p, [first.id], "orange") is False             # all had it: off again
    assert flags.of(first) == ["red"]
    other = p.video_tracks()[0].clips[1]
    assert flags.of(other) == []


def test_clear_and_select(p):
    a, b = p.video_tracks()[0].clips
    flags.toggle(p, [a.id], "pink")
    flags.toggle(p, [b.id], "pink")
    flags.toggle(p, [b.id], "amber")
    assert set(flags.flagged(p, "amber")) == {c.id for c in clips(p) if c.link == b.link}
    assert len(flags.flagged(p)) == 4
    flags.clear(p, [b.id], "pink")
    assert flags.of(b) == ["amber"]
    flags.clear(p, [a.id, b.id])
    assert flags.flagged(p) == [] and "flags" not in a.props


def test_flags_survive_the_file_and_blade(p, tmp_path):
    a = p.video_tracks()[0].clips[0]
    flags.toggle(p, [a.id], "peach")
    p.blade(20)
    assert all(flags.of(c) == ["peach"] for c in p.video_tracks()[0].clips[:2])
    q = Project.from_dict(p.to_dict())
    assert flags.of(q.video_tracks()[0].clips[0]) == ["peach"]


def test_refusals(p):
    with pytest.raises(EditError):
        flags.toggle(p, [], "pink")
    with pytest.raises(EditError):
        flags.toggle(p, [p.video_tracks()[0].clips[0].id], "green")
