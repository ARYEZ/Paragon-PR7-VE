"""Printer Lights (0.167.0, Resolve's Ctrl + numeric keypad on the COLOR page): each press moves the current node's
Offset one printer point on red, green, blue or all three, held in the wheel's range; each press is one Undo step and
the rendered frame really changes that channel."""
from PySide6.QtGui import QKeySequence

from test_color import mlt_px, settle, win  # noqa: F401  (fixture)

from pr7ve import grade, nodes


def test_points_and_limits():
    assert grade.printer_light((0, 0, 0), "red", 3) == (3 * grade.PRINTER_POINT, 0.0, 0.0)
    assert grade.printer_light((0.1, 0.1, 0.1), "master", -2) == tuple([round(0.1 - 2 * grade.PRINTER_POINT, 4)] * 3)
    assert grade.printer_light((0.499, 0, 0), "red", 5)[0] == 0.5           # the wheel's top
    assert grade.printer_light((0, 0, -0.5), "blue", -1)[2] == -0.5


def test_keys_change_the_offset_and_the_picture(win):
    win.acts["page_color"].trigger()
    clip = win.project.track("v1").clips[0]
    win.color.choose(clip.id)
    settle(win)
    before = mlt_px(win, clip.start + 5)
    assert win.acts["printer_red_up"].shortcut() == QKeySequence("Ctrl+Num+7")
    for _ in range(20):
        win.acts["printer_red_up"].trigger()
    win.acts["printer_blue_down"].trigger()
    settle(win)
    clip = win.project.track("v1").clips[0]
    off = nodes.node_grade(clip, 0)["offset"]
    assert off[0] == round(20 * grade.PRINTER_POINT, 4) and off[1] == 0 and off[2] == -grade.PRINTER_POINT
    after = mlt_px(win, clip.start + 5)
    assert after[0] > before[0] + 15 and abs(after[1] - before[1]) <= 3
    win.undo()                                               # the blue press alone
    clip = win.project.track("v1").clips[0]
    assert nodes.node_grade(clip, 0)["offset"][2] == 0 and nodes.node_grade(clip, 0)["offset"][0] > 0


def test_only_on_the_color_page(win):
    win.acts["printer_master_up"].trigger()                  # EDIT page: nothing happens
    assert tuple(win.project.track("v1").clips[0].get("offset")) == (0.0, 0.0, 0.0)
