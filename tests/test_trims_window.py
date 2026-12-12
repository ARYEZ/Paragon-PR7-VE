"""Trim Edit mode in the real window (offscreen): T, mouse drags on the timeline (roll on a cut, ripple beside it, slip
in a clip, slide on its name bar) shown live and made one Undo step on release; , . and Shift for five frames, V the
nearest edit point, U its side, E to the playhead, Esc; nudging chosen clips with no edit point; the status line."""
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import trims
from pr7ve.main_window import MainWindow
from pr7ve.timeline_view import NAME_H


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"])])
    bands, red = (m.id for m in w.project.files())

    def build(p):
        a = p.place(bands, "v1", "a1", 0, 20, 49)                  # 0-29
        r = p.place(red, "v1", "a1", 30, 10, 39)                   # 30-59
        p.ids = {"a": a[0].id, "r": r[0].id, "a_snd": a[1].id}
    w.edit(build, "Place")
    w.ids = w.project.ids
    w.tl.ppf = 12.0
    w.tl.first = 0
    w.set_tool("trim")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def clip(w, key):
    return w.project.find(w.ids[key])[1]


def lane_y(w, part="slip"):
    i = [t.id for t in w.tl.lanes()].index("v1")
    r = w.tl.lane_rect(i)
    c = clip(w, "a")
    top = w.tl.clip_rect(i, c).top()
    return int(top + NAME_H / 2) if part == "slide" else int(r.center().y() + 10)


def drag(w, x0, y, frames):
    tl = w.tl
    a, b = QPoint(int(x0), y), QPoint(int(x0 + frames * tl.ppf), y)
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a)
    QTest.mouseMove(tl, QPoint((a.x() + b.x()) // 2, y))
    QTest.mouseMove(tl, b)
    return a, b


def release(w, b):
    QTest.mouseRelease(w.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b)


def test_t_and_what_a_click_chooses(win):
    win.set_tool("select")
    win.acts["tool_trim"].trigger()
    assert win.tl.tool == "trim" and win.tool_keys["trim"].isChecked()
    tl, y, cut = win.tl, lane_y(win), win.tl.x_of(30)
    assert tl.trim_hit(QPoint(int(cut), y)) == {"mode": "roll", "left": win.ids["a"], "right": win.ids["r"]}
    assert tl.trim_hit(QPoint(int(cut) - 5, y)) == {"mode": "ripple", "clip": win.ids["a"], "edge": "out"}
    assert tl.trim_hit(QPoint(int(cut) + 5, y)) == {"mode": "ripple", "clip": win.ids["r"], "edge": "in"}
    assert tl.trim_hit(QPoint(int(tl.x_of(10)), y))["mode"] == "slip"
    assert tl.trim_hit(QPoint(int(tl.x_of(10)), lane_y(win, "slide")))["mode"] == "slide"
    assert "TRIM · CLICK AN EDGE" in win.status_right.text()


def test_roll_drag_is_shown_live_then_one_undo_step(win, qapp):
    steps = len(win.history.undo_stack)
    a, b = drag(win, win.tl.x_of(30), lane_y(win), 5)
    d = win.tl._drag
    assert d["delta"] == 5 and d["preview"].find(win.ids["r"])[1].start == 35
    assert clip(win, "r").start == 30                            # nothing changed yet
    release(win, b)
    assert clip(win, "a").frames == 35 and clip(win, "r").start == 35 and clip(win, "r").src_in == 15
    assert len(win.history.undo_stack) == steps + 1
    assert "ROLL" in win.status_right.text()
    win.acts["undo"].trigger()
    assert clip(win, "r").start == 30


def test_ripple_slip_and_slide_drags(win):
    _a, b = drag(win, win.tl.x_of(30) - 5, lane_y(win), 4)           # bands' tail, rippling red later
    release(win, b)
    assert clip(win, "a").frames == 34 and clip(win, "a_snd").frames == 34 and clip(win, "r").start == 34
    _a, b = drag(win, win.tl.x_of(10), lane_y(win), -3)              # slip: dragging left shows later frames
    release(win, b)
    assert clip(win, "a").src_in == 23 and clip(win, "a").start == 0 and clip(win, "a").frames == 34
    _a, b = drag(win, win.tl.x_of(45), lane_y(win, "slide"), -4)     # slide red earlier: bands gives its tail
    release(win, b)
    assert clip(win, "r").start == 30 and clip(win, "a").frames == 30 and clip(win, "r").src_in == 10


def test_keys_nudge_extend_nearest_side_and_esc(win):
    win.seek(28)
    win.acts["nearest_edit"].trigger()                               # V: the cut at 30, rolling
    assert win.tl.trim_sel == {"mode": "roll", "left": win.ids["a"], "right": win.ids["r"]}
    assert win.player.position == 30
    win.acts["nudge_right"].trigger()
    assert clip(win, "r").start == 31
    win.acts["nudge_left_many"].trigger()
    assert clip(win, "r").start == 26
    win.acts["edit_side"].trigger()                                  # U: red's head (ripple)
    assert win.tl.trim_sel == {"mode": "ripple", "clip": win.ids["r"], "edge": "in"}
    win.acts["edit_side"].trigger()
    assert win.tl.trim_sel["clip"] == win.ids["a"] and win.tl.trim_sel["edge"] == "out"
    win.seek(40)
    win.acts["extend_edit"].trigger()                                # E: bands' tail to the playhead, red rippled on
    assert clip(win, "a").end == 40 and clip(win, "r").start == 40
    win.set_trim_sel({"mode": "slip", "clip": win.ids["r"]})
    steps = len(win.history.undo_stack)
    win.nudge(-1000)                                                 # as far as the source goes
    assert clip(win, "r").src_in + clip(win, "r").frames - 1 == 59
    assert len(win.history.undo_stack) == steps + 1
    win.nudge(-1)                                                    # at the limit: said, no Undo step
    assert len(win.history.undo_stack) == steps + 1 and "can't go any further" in win.said[-1][1]
    win.acts["clearrange"].trigger()                                 # Esc
    assert win.tl.trim_sel is None


def test_nudge_moves_chosen_clips_without_an_edit_point(win):
    win.set_tool("select")
    win.edit(lambda p: p.move([win.ids["r"]], 5, 0), "Gap")          # a gap so it can move both ways
    win.tl.selected = set(win.project.linked([win.ids["r"]]))
    win.acts["nudge_left"].trigger()
    assert clip(win, "r").start == 34
    win.acts["nudge_right_many"].trigger()
    assert clip(win, "r").start == 39
    assert trims.still_there(win.project, None) is False


def test_dynamic_trim_plays_from_the_edit_and_k_trims(win, qapp):
    from conftest import wait
    win.seek(28)
    win.acts["l"].trigger()                                          # W off: L just plays
    assert wait(lambda: win.player.position > 30, timeout=5)
    win.acts["k"].trigger()
    assert clip(win, "r").start == 30
    win.acts["dynamictrim"].trigger()                                # W
    assert win.dynamic_trim and win.acts["dynamictrim"].isChecked()
    win.acts["nearest_edit"].trigger()                               # V: roll the cut at 30
    assert "DYNAMIC TRIM" in win.status_right.text()
    win.seek(10)
    steps = len(win.history.undo_stack)
    win.acts["l"].trigger()                                          # plays from the edit point, not from 10
    assert win.player.position == 30                                 # from the edit point, not from 10
    assert wait(lambda: win.player.position >= 36, timeout=5)
    win.acts["k"].trigger()                                          # K: the cut moves by what was played
    moved = clip(win, "r").start - 30
    assert 0 < moved < 20, moved
    assert clip(win, "a").end == clip(win, "r").start and win.player.position == clip(win, "r").start
    assert len(win.history.undo_stack) == steps + 1
    win.undo()
    assert clip(win, "r").start == 30
    win.set_trim_sel({"mode": "roll", "left": win.ids["a"], "right": win.ids["r"]})
    win.acts["j"].trigger()                                          # J: backwards from the edit
    assert wait(lambda: win.player.position <= 26, timeout=5)
    win.acts["k"].trigger()
    assert clip(win, "r").start < 30
    win.acts["dynamictrim"].trigger()                                # W again: off
    assert not win.dynamic_trim
