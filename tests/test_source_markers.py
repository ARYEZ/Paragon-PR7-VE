"""Source clip markers (Resolve's): M in the source viewer marks the media pool file (not the timeline), Shift+Up /
Down step through them there, the viewer names the one under the playhead, and a clip edited in from the file carries
the markers inside its range as clip markers at the right timeline frames; saved with the project, one Undo step."""
import pytest

from test_source_viewer_window import win  # noqa: F401  (fixture)

from pr7ve import clipmarkers, srcmarkers
from pr7ve.project import EditError, Project


def test_m_in_the_source_viewer_marks_the_file(win):
    win.pool.append.emit("m1")                                    # bands.mp4 in the source viewer
    win.seek(30)
    win.add_marker()
    assert [d["frame"] for d in srcmarkers.of(win.project.media["m1"])] == [30]
    assert win.project.markers == {}                              # not a timeline marker at frame 30
    win.seek(70)
    win.add_marker()
    win.seek(0)
    win.jump_marker(1)
    assert win.player.position == 30
    win._sync()
    assert "MARKER" in win.viewer_info.text()
    win.jump_marker(1)
    assert win.player.position == 70
    win.answers["marker"] = {"name": "Wave", "note": "", "color": "orange", "frames": 1}
    win.add_marker()                                              # M on one: its dialog
    assert srcmarkers.at(win.project.media["m1"], 70)["name"] == "Wave"
    assert Project.from_dict(win.project.to_dict()).media["m1"].markers[1]["name"] == "Wave"
    win.undo()
    assert srcmarkers.at(win.project.media["m1"], 70)["name"] == ""

    win.source["marks"] = [20, 59]                                # In 20 .. Out 59: frame 30 inside, 70 outside
    win.acts["toggleviewer"].trigger()
    win.seek(100)
    win.acts["toggleviewer"].trigger()
    win.edit_key("overwrite")
    c = next(c for c in win.project.track("v1").clips if c.media == "m1")
    assert [(f, m["frame"]) for f, m in clipmarkers.shown(c)] == [(c.start + 10, 30)]


def test_refusals(win):
    p = win.project
    with pytest.raises(EditError, match="isn't in the clip"):
        srcmarkers.add(p, "m1", 10_000)
    srcmarkers.add(p, "m1", 5)
    with pytest.raises(EditError, match="already"):
        srcmarkers.add(p, "m1", 5)
    srcmarkers.delete(p, "m1")
    assert p.media["m1"].markers == []
