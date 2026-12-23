"""ColorTrace (0.415.0), as Resolve's: a graded timeline, a re-cut of the same shots (moved, trimmed, split, one new
shot), and the grades traced onto the re-cut by media and source frames; unmatched clips keep theirs. Undo too."""
import pytest

from pr7ve import colortrace, nodes, timelines
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project


def graded():
    """Timeline 1: a.mov 0..49 (saturation 0.5), b.mov 0..49 (gain lifted, a second node), c.mov 0..49 (plain)."""
    p = Project()
    timelines.ensure(p)
    for name in ("a.mov", "b.mov", "c.mov", "d.mov"):
        p.add_media(f"/x/{name}", {"frames": 200, "width": 1920, "height": 1080, "video": True, "audio": True})
    p.place("m1", "v1", "a1", 0, 0, 49)
    p.place("m2", "v1", "a1", 50, 0, 49)
    p.place("m3", "v1", "a1", 100, 0, 49)
    v = {c.media: c for c in p.tracks[0].clips}
    p.set_props([v["m1"].id], saturation=0.5)
    p.set_props([v["m2"].id], gain=(1.2, 1.2, 1.2))
    p.set_props([v["m2"].id], **nodes.add_node(p.find(v["m2"].id)[1], 0)[0])
    return p


def recut(p):
    """Timeline 2: b first and trimmed (10..39), a split in two (0..19, 20..49), then d.mov (never graded)."""
    first = p.timeline
    timelines.new(p, "Re-cut")
    p.place("m2", "v1", "a1", 0, 10, 39)
    p.place("m1", "v1", "a1", 30, 0, 19)
    p.place("m1", "v1", "a1", 50, 20, 49)
    p.place("m4", "v1", "a1", 80, 0, 29)
    return first


def test_grades_follow_the_shots_into_the_recut():
    p = graded()
    first = recut(p)
    changed, missing = colortrace.trace(p, first)
    v = sorted(p.tracks[0].clips, key=lambda c: c.start)
    assert changed == 3 and missing == ["d.mov"]
    assert tuple(v[0].get("gain")) == (1.2, 1.2, 1.2) and len(nodes.chain(v[0])) == 2
    assert v[1].get("saturation") == 0.5 and v[2].get("saturation") == 0.5
    assert v[3].get("saturation") == 1.0                          # no partner: its own grade kept
    with pytest.raises(EditError, match="open"):
        colortrace.trace(p, p.timeline)


def test_nothing_in_common_is_refused():
    p = graded()
    first = p.timeline
    timelines.new(p, "Other")
    p.place("m4", "v1", "a1", 0, 0, 29)
    with pytest.raises(EditError, match="same shots"):
        colortrace.trace(p, first)


def test_the_window_traces_in_one_undo_step(qapp):
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    try:
        p = graded()
        first = recut(p)
        w._load_project(p)
        w.answers["colortrace_from"] = lambda payload: first
        steps = len(w.history.undo_stack)
        w.color_trace()
        v = sorted(w.project.tracks[0].clips, key=lambda c: c.start)
        assert v[1].get("saturation") == 0.5 and len(w.history.undo_stack) == steps + 1
        assert "3 clips graded" in w.said[-1][1] and "d.mov" in w.said[-1][1]
        w.undo()
        assert sorted(w.project.tracks[0].clips, key=lambda c: c.start)[1].get("saturation") == 1.0
    finally:
        w.answers["unsaved"] = "discard"
        w.close()
