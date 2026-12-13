"""Show Duplicate Frames (Resolve's View menu): the repeated part of each clip, paired by colour, on the timeline."""
import pytest

from pr7ve import edits, markers
from pr7ve.project import Project


@pytest.fixture
def proj(media):
    p = Project()
    a = p.add_media(media["bands"], {"frames": 100, "width": 320, "height": 180, "video": True, "audio": True})
    b = p.add_media(media["red"], {"frames": 60, "width": 320, "height": 180, "video": True, "audio": True})
    v, au = p.video_tracks()[0].id, p.audio_tracks()[0].id
    p.place(a.id, v, au, 0, 10, 39)          # bands 10..39 at 0..29
    p.place(b.id, v, au, 30, 0, 19)          # red: used once
    p.place(a.id, v, au, 50, 30, 59)         # bands 30..59 at 50..79: 30..39 are used twice
    return p, a, b


def clip_at(p, frame):
    return next(c for t in p.video_tracks() for c in t.clips if c.start <= frame < c.end)


def test_overlap_marked_on_both_uses(proj):
    p, a, b = proj
    d = edits.duplicate_frames(p)
    first, third = clip_at(p, 0), clip_at(p, 50)
    assert d == {first.id: [(20, 29, list(markers.COLORS)[0])], third.id: [(50, 59, list(markers.COLORS)[0])]}
    assert clip_at(p, 30).id not in d


def test_no_overlap_disabled_and_retimed_left_out(proj):
    p, a, b = proj
    third = clip_at(p, 50)
    third.src_in, third.src_out = 40, 69                     # no shared frames any more
    assert edits.duplicate_frames(p) == {}
    third.src_in, third.src_out = 30, 59
    third.props["disabled"] = True
    assert edits.duplicate_frames(p) == {}
    third.props.pop("disabled")
    v2 = p.add_track("video").id
    p.place(b.id, v2, None, 100, 0, 9)                          # red twice, on another track: its own colour
    p.place(b.id, v2, None, 120, 5, 14)
    d = edits.duplicate_frames(p)                            # red 0..19 at 30, 0..9 at 100, 5..14 at 120
    rose = list(markers.COLORS)[1]
    assert d[clip_at(p, 30).id] == [(30, 44, rose)]          # repeated by both: one merged bar
    assert d[clip_at(p, 100).id] == [(100, 109, rose)]
    assert d[clip_at(p, 120).id] == [(120, 129, rose)]


def test_view_menu_toggle_remembered(qapp, proj):
    from pr7ve import settings
    from pr7ve.main_window import MainWindow
    p, _, _ = proj
    w = MainWindow(audio=False)
    w.sync = True
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w._load_project(p)
        assert w.tl.dups == {}                               # off by default, as Resolve
        w.acts["tldups"].trigger()
        assert settings.get("timeline_dups") == "1" and len(w.tl.dups) == 2
        w.tl.grab()                                          # paints the bars without trouble
        w.edit(lambda q: q.delete([clip_at(q, 50).id]), "Delete")
        assert w.tl.dups == {}                               # kept in step with edits
        w.acts["tldups"].trigger()
        assert settings.get("timeline_dups") == "0"
    finally:
        w.close()
