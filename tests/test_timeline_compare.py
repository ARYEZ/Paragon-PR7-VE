"""Resolve's Compare with Current Timeline (0.292.0): lane by lane differences between two timelines (added, removed,
changed: settings, moved, trimmed, slipped), markers on the open timeline, the File menu, one Undo step."""
import pytest

from pr7ve import timelinecompare, timelines
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project


def made():
    p = Project()
    timelines.ensure(p)
    for name, frames in (("a.mov", 100), ("b.mov", 100), ("c.mov", 100), ("d.mov", 100)):
        p.add_media(f"/x/{name}", {"frames": frames, "width": 1920, "height": 1080, "video": True, "audio": True})
    p.place("m1", "v1", "a1", 0, 0, 49)          # 0..49
    p.place("m2", "v1", "a1", 50, 0, 49)         # 50..99
    p.place("m3", "v1", "a1", 100, 0, 49)        # 100..149
    return p


def test_the_same_timeline_twice_matches():
    p = made()
    copy = timelines.duplicate(p, p.timeline)
    assert timelinecompare.differences(p, copy) == []
    assert timelinecompare.summary([]) == "The timelines match"
    with pytest.raises(EditError):
        timelinecompare.differences(p, p.timeline)


def test_every_kind_of_difference():
    p = made()
    old = timelines.duplicate(p, p.timeline, "Old cut")
    v1 = p.tracks[0].clips
    first, second, third = sorted(v1, key=lambda c: c.start)
    p.set_props([first.id], saturation=0.2)                        # changed: settings
    p.trim(second.id, "out", -10)                                 # changed: length (and its sound)
    p.delete([third.id] + [c.id for c in p.audio_tracks()[0].clips if c.link == third.link])   # removed
    p.place("m4", "v1", None, 200, 10, 29)                          # added (picture only)
    diffs = timelinecompare.differences(p, old)
    got = [(d["frame"], d["lane"], d["kind"]) for d in diffs]
    assert got == [(0, "V1", "changed"), (50, "V1", "changed"), (50, "A1", "changed"),
                   (100, "V1", "removed"), (100, "A1", "removed"), (200, "V1", "added")]
    assert diffs[0]["detail"] == "settings changed" and diffs[0]["name"] == "a.mov"
    assert diffs[1]["detail"] == "length 50 -> 40"
    assert diffs[-1]["detail"] == "20 frames"
    assert timelinecompare.summary(diffs) == "1 added, 2 removed, 3 changed"
    # the other way round: what was removed here is added there
    back = timelinecompare.differences(p, p.timeline, current=old)
    assert [(d["frame"], d["kind"]) for d in back if d["lane"] == "V1"] == [
        (0, "changed"), (50, "changed"), (100, "added"), (200, "removed")]


def test_moved_and_slipped():
    p = made()
    old = timelines.duplicate(p, p.timeline)
    clips = sorted(p.tracks[0].clips, key=lambda c: c.start)
    p.delete([clips[2].id], ripple=False)
    p.move([clips[1].id], 30)                                       # its linked sound moves too
    c = clips[0]
    c.src_in, c.src_out = 5, 54                                       # slipped by hand (same place, other frames)
    diffs = {(d["lane"], d["frame"]): d for d in timelinecompare.differences(p, old)}
    assert diffs[("V1", 80)]["kind"] == "changed" and diffs[("V1", 80)]["detail"] == "moved +30"
    assert diffs[("V1", 0)]["kind"] == "changed" and diffs[("V1", 0)]["detail"] == "slipped"


def test_markers_on_the_open_timeline():
    p = made()
    old = timelines.duplicate(p, p.timeline, "Old cut")
    first = min(p.tracks[0].clips, key=lambda c: c.start)
    p.set_props([first.id], saturation=0.2)
    p.place("m4", "v1", None, 200, 0, 9)
    p.markers[200] = {"name": "Mine"}                                 # an existing marker is kept
    diffs = timelinecompare.differences(p, old)
    assert timelinecompare.mark(p, diffs, "Old cut") == 1
    m = p.markers[0]
    assert m["name"] == "CHANGED vs Old cut" and m["color"] == "pink" and "V1 CHANGED: a.mov" in m["note"]
    assert p.markers[200]["name"] == "Mine"


@pytest.fixture
def win(qapp):
    w = MainWindow(audio=False)
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w._load_project(made())
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def test_window_compares_and_marks(win):
    p = win.project
    win.duplicate_timeline()
    other = [m for m in timelines.all_of(win.project) if m.id != win.project.timeline][0]
    win.answers["timeline_compare"] = lambda payload: False
    assert win.compare_timeline() == [] and "match" in win.said[-1][1]
    clip = min(win.project.tracks[0].clips, key=lambda c: c.start)
    win.edit(lambda q: q.set_props([clip.id], saturation=0.5), "Grade")
    asked = []
    win.answers["timeline_compare"] = lambda payload: asked.append(payload) or True
    steps = len(win.history.undo_stack)
    diffs = win.compare_timeline()
    assert asked[0][0] == other.name and [d["kind"] for d in diffs] == ["changed"]
    assert 0 in win.project.markers and len(win.history.undo_stack) == steps + 1
    assert "COMPARED WITH" in win.status_right.text()
    win.undo()
    assert 0 not in win.project.markers
    assert "comparetimeline" in win.acts and p is not None


def test_window_asks_which_timeline(win):
    win.answers["timeline_compare"] = lambda payload: False
    win.compare_timeline()
    assert "no other timeline" in win.said[-1][1]
    win.duplicate_timeline()
    win.duplicate_timeline()
    names = []
    win.answers["compare_with"] = lambda others: names.append([n for _, n in others]) or None
    assert win.compare_timeline() is None and len(names[0]) == 2
