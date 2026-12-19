"""Choosing a gap (Resolve: a click between two clips) and closing it with Delete / Backspace: what follows moves up
on every track that ripples, picture and sound in sync; refused when another rippling track has a clip in the gap.
Checked in the built timeline and in the window (one Undo step)."""
import pytest
from conftest import close_to

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import build, edits
from pr7ve.project import EditError
from test_clip_duration import layout, proj, two_clips, win  # noqa: F401


def test_a_gap_is_found_and_closed(eng, proj):  # noqa: F811
    two_clips(proj)                                        # bands 0..29, red 30..59
    edits.insert_gap(proj, 30, 10)                         # red now 40..69 on both tracks
    v, a = proj.video_tracks()[0], proj.audio_tracks()[0]
    assert edits.gap_at(proj, v.id, 35) == (30, 40)
    assert edits.gap_at(proj, v.id, 10) is None and edits.gap_at(proj, v.id, 80) is None   # a clip / after the end
    assert edits.close_gap(proj, v.id, 30, 40) == 10
    assert layout(proj)[0][1][1] == 30 and layout(proj, "audio")[0][1][1] == 30   # both tracks moved up
    assert close_to(build.Timeline(eng, proj).producer.picture(31).pixel(160, 90), (255, 0, 0))
    with pytest.raises(EditError):
        edits.close_gap(proj, v.id, 30, 40)                # not there any more


def test_another_track_in_the_way_is_refused(proj):  # noqa: F811
    two_clips(proj)
    edits.insert_gap(proj, 30, 10)
    v2 = proj.add_track("video")
    proj.place("m3", v2.id, None, 32, 0, 4)                # blue on V2 inside the gap
    v = proj.video_tracks()[0]
    with pytest.raises(EditError, match="has a clip in that gap"):
        edits.close_gap(proj, v.id, 30, 40)
    v2.props["auto"] = "off"                               # its Auto Track Selector off: it stays, the rest closes
    edits.close_gap(proj, v.id, 30, 40)
    assert layout(proj)[0][1][1] == 30 and proj.track(v2.id).clips[0].start == 32


def test_click_and_delete_in_the_window(qapp, win):  # noqa: F811
    win.edit(lambda p: two_clips(p), "Setup")
    win.edit(lambda p: edits.insert_gap(p, 30, 10), "Gap")
    qapp.processEvents()
    tl = win.tl
    v = win.project.video_tracks()[0]
    lane = next(i for i, t in enumerate(tl.lanes()) if t.id == v.id)
    y = int(tl.lane_rect(lane).center().y())
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(tl.x_of(35)), y))
    assert tl.gap == (v.id, 30, 40) and not tl.selected
    win.acts["delete"].trigger()                           # Backspace
    assert layout(win.project)[0][1][1] == 30 and tl.gap is None
    win.undo()
    assert layout(win.project)[0][1][1] == 40
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(tl.x_of(35)), y))
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(tl.x_of(10)), y))
    assert tl.gap is None and tl.selected                  # clicking a clip drops the gap
