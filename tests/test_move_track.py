"""Resolve's Alt+Up / Alt+Down: chosen clips move one track up or down the screen at the same time."""
import pytest

from pr7ve import edits
from pr7ve.project import EditError, Media, Project


def two_tracks():
    p = Project(320, 180)
    p.media["m1"] = Media("m1", "/x/a.mov", "a.mov", 200)
    p.add_track("video")
    p.add_track("audio")
    v, a = p.place("m1", "v1", "a1", 10)
    return p, v, a


def test_picture_goes_up_and_sound_goes_up_the_screen():
    p, v, a = two_tracks()
    vid = v if isinstance(v, str) else v.id
    aid = a if isinstance(a, str) else a.id
    t, c = p.find(vid)
    assert t.id == "v1"
    edits.move_track(p, [vid], up=True)
    t2, c2 = p.find(vid)
    assert t2.name == "V2" and c2.start == 10
    assert p.find(aid)[0].name == "A1"           # only the chosen clip moves
    edits.move_track(p, [aid], up=False)
    assert p.find(aid)[0].name == "A2"
    edits.move_track(p, [aid], up=True)
    assert p.find(aid)[0].name == "A1"


def test_refusals_and_overwrite():
    p, v, a = two_tracks()
    vid = v if isinstance(v, str) else v.id
    with pytest.raises(EditError):
        edits.move_track(p, [vid], up=False)      # no video track under V1
    v2 = [t for t in p.tracks if t.name == "V2"][0]
    p.add_title("text", v2.id, 0, 50)
    edits.move_track(p, [vid], up=True)           # lands over the title: overwritten from 10 on
    starts = sorted((c.start, c.end) for c in v2.clips)
    assert starts[0] == (0, 10) and starts[1][0] == 10
    v2.locked = True
    with pytest.raises(EditError):
        edits.move_track(p, [vid], up=False)
