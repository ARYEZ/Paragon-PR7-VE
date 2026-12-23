"""Several edit points trimmed together (0.425.0), as Resolve's Ctrl+click in Trim Edit mode: Ctrl+click adds an edit
point to the choice (again takes it out), a nudge or a drag on one of them moves them all by the same frames in one
Undo step, and one at its limit holds the others back so they stay in step."""
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import trims
from tests.test_trims_window import clip, lane_y, release, win  # noqa: F401  (the fixture)


def ctrl_click(w, x, y):
    QTest.mouseClick(w.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, QPoint(int(x), y))


def second_cut(w):
    """A clip on V2 from 0 to 19 and another from 20 to 39: a second cut at 20."""
    bands, red = (m.id for m in w.project.files())

    def build(p):
        v2 = p.add_track("video").id
        x = p.place(bands, v2, None, 0, 0, 19)[0]
        y = p.place(red, v2, None, 20, 0, 19)[0]
        p.ids2 = {"x": x.id, "y": y.id, "v2": v2}
    w.edit(build, "More")
    return w.project.ids2


def y_of(w, track):
    i = [t.id for t in w.tl.lanes()].index(track)
    return int(w.tl.lane_rect(i).center().y() + 10)


def test_ctrl_click_chooses_and_nudge_moves_both(win):
    ids = second_cut(win)
    win.tl.ppf = 12.0
    win.tl.update()
    QTest.mouseClick(win.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(win.tl.x_of(30)), lane_y(win)))                 # the cut at 30: a roll
    ctrl_click(win, win.tl.x_of(20), y_of(win, ids["v2"]))                     # + the V2 cut at 20
    sel = win.tl.trim_sel
    assert sel["mode"] == "multi" and len(trims.parts(sel)) == 2
    assert "2 EDIT POINTS" in win.trim_status()
    steps = len(win.history.undo_stack)
    win.acts["nudge_right"].trigger()
    win.acts["nudge_right"].trigger()
    assert clip(win, "r").start == 32 and win.project.find(ids["y"])[1].start == 22
    assert clip(win, "a").frames == 32 and win.project.find(ids["x"])[1].frames == 22
    assert len(win.history.undo_stack) == steps + 2
    ctrl_click(win, win.tl.x_of(22), y_of(win, ids["v2"]))                     # again: taken out
    assert win.tl.trim_sel["mode"] == "roll" and win.tl.trim_sel["left"] == win.ids["a"]


def test_drag_on_one_moves_all_and_a_limit_holds_them(win):
    ids = second_cut(win)
    win.tl.ppf = 12.0
    p = win.project
    win.set_trim_sel({"mode": "multi", "sels": [{"mode": "roll", "left": win.ids["a"], "right": win.ids["r"]},
                                                 {"mode": "roll", "left": ids["x"], "right": ids["y"]}]})
    y = y_of(win, ids["v2"])
    a, b = QPoint(int(win.tl.x_of(20)), y), QPoint(int(win.tl.x_of(23)), y)
    QTest.mousePress(win.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a)
    QTest.mouseMove(win.tl, QPoint((a.x() + b.x()) // 2, y))
    QTest.mouseMove(win.tl, b)
    release(win, b)
    assert p.find(ids["y"])[1].start == 23 and clip(win, "r").start == 33
    # V2's red now starts at its source frame 3: rolling 10 earlier would need frames it hasn't got
    win.nudge(-10)
    assert p.find(ids["y"])[1].src_in == 0 and p.find(ids["y"])[1].start == 20
    assert clip(win, "r").start == 30 and clip(win, "r").src_in == 10          # moved the same 3, not 10
