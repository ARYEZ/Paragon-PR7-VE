"""Shuffle insert (Resolve's Ctrl+Shift+drag): clips leave their place (the gap closes) and go in at the nearest edit,
pushing the rest on; picture and sound stay in sync and the timeline keeps its length."""
import pytest

from pr7ve import edits
from pr7ve.edits import EditError
from pr7ve.project import Media, Project


@pytest.fixture
def p():
    p = Project()
    for m in ("ma", "mb", "mc"):
        p.media[m] = Media(m, f"/x/{m}.mov", f"{m}.mov", 100)
    v, a = p.video_tracks()[0], p.audio_tracks()[0]
    for i, m in enumerate(("ma", "mb", "mc")):
        p.place(m, v.id, a.id, i * 30, 0, 29)              # A 0-30, B 30-60, C 60-90
    return p


def order(t):
    return [(c.media, c.start, c.end) for c in t.clips]


def test_a_clip_moves_after_the_next_ones(p):
    v, a = p.video_tracks()[0], p.audio_tracks()[0]
    first = v.clips[0]
    edits.shuffle_insert(p, [first.id], 58)                 # dropped near the end of C: the nearest edit is 60 -> 60
    assert order(v) == [("mb", 0, 30), ("mc", 30, 60), ("ma", 60, 90)]
    assert order(a) == order(v)                             # sound followed
    assert p.length == 90


def test_lands_on_the_nearest_edit_never_mid_clip(p):
    v = p.video_tracks()[0]
    last = v.clips[2]
    edits.shuffle_insert(p, [last.id], -48)                 # 60 - 48 = 12: nearest edit after removal is 0
    assert order(v) == [("mc", 0, 30), ("ma", 30, 60), ("mb", 60, 90)]
    edits.shuffle_insert(p, [v.clips[0].id], 20)            # 20: after C comes out the edits are 0, 30, 60: 30 wins
    assert [c.media for c in v.clips] == ["ma", "mc", "mb"]
    assert all(c.end - c.start == 30 for c in v.clips) and p.length == 90


def test_refusals(p):
    v = p.video_tracks()[0]
    with pytest.raises(EditError):
        edits.shuffle_insert(p, [v.clips[0].id], 0)
    with pytest.raises(EditError):
        edits.shuffle_insert(p, [v.clips[0].id], -5)
    v.locked = True
    with pytest.raises(EditError):
        edits.shuffle_insert(p, [v.clips[1].id], 30)
