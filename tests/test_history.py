"""Resolve's Undo History: every step by name, and going back or forward to any of them in one go."""
import json

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from test_color import win  # noqa: F401  (a window with the bands clip at 0..99 and the red one at 100..159)

from pr7ve.project import History, Project


def _clips(p):
    return [(c.start, c.end) for c in p.track("v1").clips]


def test_named_steps_and_going_to_any_of_them():
    p = Project(320, 180)
    p.add_media("/x/a.mp4", {"frames": 100, "video": True, "audio": False, "width": 320, "height": 180})
    h = History(p)
    states = [_clips(h.project)]
    for name, start in (("Insert", 0), ("Overwrite", 100), ("Append", 200)):
        h.before(name)
        h.project.place("m1", "v1", None, start, 0, 49)
        states.append(_clips(h.project))
    assert h.steps() == [(History.FIRST, True), ("Insert", True), ("Overwrite", True), ("Append", True)]
    assert h.position() == 3
    assert h.go(1) == 2 and _clips(h.project) == states[1]
    assert h.steps() == [(History.FIRST, True), ("Insert", True), ("Overwrite", False), ("Append", False)]
    assert h.go(3) == 2 and _clips(h.project) == states[3]                # forward again, names kept
    assert [n for n, _ in h.steps()] == [History.FIRST, "Insert", "Overwrite", "Append"]
    assert h.go(0) == 3 and _clips(h.project) == states[0]
    assert h.go(0) == 0 and h.go(-5) == 0 and h.go(99) == 3            # clamped
    h.go(1)
    h.before("Blade")                                                    # a new step drops the undone ones
    assert [n for n, _ in h.steps()] == [History.FIRST, "Insert", "Blade"]
    assert "_label" not in Project.from_dict(json.loads(json.dumps(h.undo_stack[-1]))).to_dict()


def test_the_history_window(win):  # noqa: F811
    first = _clips(win.project)
    win.edit(lambda p: p.blade(50), "Blade")
    win.edit(lambda p: p.delete([p.track("v1").clips[0].id]), "Delete")
    after = _clips(win.project)
    win.acts["history"].trigger()
    hw = win.history_window
    assert hw.isVisible()
    names = [hw.list.item(i).text() for i in range(hw.list.count())]
    n = len(names)
    assert names[0] == History.FIRST.upper() and names[-2:] == [f"{n - 2:02d}   Blade", f"{n - 1:02d}   Delete"]
    blade_row = len(names) - 2
    assert hw.list.currentRow() == len(names) - 1
    item = hw.list.item(blade_row)
    QTest.mouseClick(hw.list.viewport(), Qt.MouseButton.LeftButton, pos=hw.list.visualItemRect(item).center())
    assert len(win.project.track("v1").clips) == 3 and _clips(win.project) != after          # back to after Blade
    assert hw.list.currentRow() == blade_row and "1 UNDONE" in hw.note.text()
    # the rebuilt timeline is that state: frame 75 is the bands clip's second piece, from MLT
    assert win.timeline.producer.picture(75, 320, 180).pixel(160, 90)[:3] != (0, 0, 0)
    win.go_history(0)                                                    # before every step
    assert _clips(win.project) != after and "UNDONE" in hw.note.text()
    win.redo()                                                          # Ctrl+Shift+Z still steps one at a time
    assert hw.list.currentRow() == 1
    win.go_history(hw.list.count() - 1)
    assert _clips(win.project) == after
    assert first != after
