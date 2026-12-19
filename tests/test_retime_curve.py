"""Resolve's Retime Curve (Ctrl+Shift+C): the source frame each clip frame shows; dragging a speed point's dot up or
down sets the frame it shows, and the speeds either side follow (the clip keeps its length). Checked on real frames."""
import pytest
from conftest import band, close_to
from test_speed_window import clip, px, win  # noqa: F401  (fixture)

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import speed
from pr7ve.project import Clip


def test_set_point_source_changes_both_speeds():
    c = Clip(id="c1", media="m1", start=0, src_in=0, src_out=99)
    speed.add_point(c, 50)
    assert speed.curve(c) == [(0, 0.0), (50, 50.0), (99, 99.0)]
    speed.set_point_source(c, 50, 20, 99)
    assert [round(p, 3) for _w, p, _s in speed.pieces(c)][:2] == [40.0, 160.0]
    assert speed.source_at(c, 25) == pytest.approx(10) and speed.source_at(c, 75) == pytest.approx(60)
    assert c.frames == 100 and speed.points(c) == [50]
    speed.set_point_source(c, 50, 50, 99)               # back on the straight line: 100 % both sides, the point kept
    assert {p for _w, p, _s in speed.pieces(c)} == {100.0} and speed.points(c) == [50]
    speed.set_point_source(c, 50, 0, 99)                # the first half holds frame 0: a freeze
    assert speed.pieces(c)[0][1] == 0
    fast = Clip(id="c2", media="m1", start=0, src_in=0, src_out=99)
    speed.add_point(fast, 1)
    with pytest.raises(ValueError):                     # 50 frames in one: past timewarp's 2000 %
        speed.set_point_source(fast, 1, 50, 99)
    assert speed.points(fast) == [1] and speed.pieces(fast)[0][1] == 100


def test_curve_drag_on_the_timeline(win, qapp):
    win.edit(lambda p: p.retime(win.clip.id, "add_point", 50), "Add speed point")
    win.tl.selected = {win.clip.id}
    win.acts["retimecurve"].trigger()                   # Ctrl+Shift+C
    assert win.clip.id in win.tl.curve_ids
    qapp.processEvents()
    tl = win.tl
    lane = next(i for i, t in enumerate(tl.lanes()) if t.kind == "video")
    c = clip(win)
    r = tl.clip_rect(lane, c)
    box, rng = tl.curve_rect(c, r), tl.curve_range(c)
    x = int(tl.x_of(c.start + 50.5))
    y = int(tl.curve_y(box, rng, 50))
    assert tl.curve_hit(QPoint(x, y)) is not None
    to = int(tl.curve_y(box, rng, 20))                  # down to source frame 20
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(x, y))
    QTest.mouseMove(tl, QPoint(x, to))
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(x, to))
    c = clip(win)
    assert c.frames == 100 and abs(speed.source_at(c, c.src_in + 50) - 20) <= 1
    assert win.project.video_tracks()[0].clips[1].start == 100            # nothing after it moved
    assert close_to(px(win, 25), band(10)) and close_to(px(win, 80), band(60))
    win.undo()
    assert close_to(px(win, 25), band(25)) and close_to(px(win, 80), band(80))
    win.acts["retimecurve"].trigger()
    assert win.clip.id not in win.tl.curve_ids
