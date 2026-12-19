"""Duplicate Track (Resolve's track head menu): a copy of the track and its clips next to it, new ids, links inside
the track kept as new links, links to other tracks dropped; the copy really plays (hide the original: the picture
stays); one Undo step."""
from test_track_menu import centre, names, win  # noqa: F401  (fixture)

from pr7ve import edits
from pr7ve.project import Clip


def test_duplicate_a_video_track(qapp, win):
    p = win.project
    v1, a1 = p.video_tracks()[0], p.audio_tracks()[0]
    p.place("m1", v1.id, a1.id, 0, 0, 59)                         # red on V1, its sound on A1 (linked)
    p.place("m2", v1.id, None, 60, 0, 29)
    v1.props["track_color"] = "orange"
    win._rebuild()
    win.track_action(v1.id, "duplicate")
    p = win.project
    v1c, v2 = p.video_tracks()
    assert v1c.id == v1.id and names(p, "video") == ["V1", "V2"]
    assert [c.media for c in v2.clips] == ["m1", "m2"] and v2.props["track_color"] == "orange"
    assert {c.id for c in v2.clips}.isdisjoint(c.id for c in v1c.clips)
    assert all(c.link is None for c in v2.clips)                  # its sound stays with the original
    assert v1c.clips[0].link == p.audio_tracks()[0].clips[0].link  # the original keeps its link
    p.track(v1.id).hidden = True
    win._rebuild()
    win.seek(10)
    qapp.processEvents()
    assert centre(win)[0] > 200                                   # the copy plays the red
    p.track(v1.id).hidden = False
    win.acts["undo"].trigger()
    assert names(win.project, "video") == ["V1"]


def test_audio_copy_goes_below_and_keeps_its_own_links(qapp, win):
    p = win.project
    a1 = p.audio_tracks()[0]
    a1.name = "Dialogue"
    a1.clips += [Clip("cx1", "m1", 0, 0, 59, "lx"), Clip("cx2", "m2", 60, 0, 29, "lx")]   # stand-ins: the test files are silent
    t = edits.duplicate_track(p, a1.id)
    assert [x.id for x in p.audio_tracks()] == [a1.id, t.id] and t.name == "Dialogue Copy"
    n1, n2 = t.clips
    assert n1.link and n1.link == n2.link and n1.link != "lx"
