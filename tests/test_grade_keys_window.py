"""Grade keyframes on the COLOR page (0.255.0): Ctrl+[ / Ctrl+] key the grade at the playhead, the controls edit the
key in force there, the jumps and deletes, Undo. Read back from MLT's frames."""
from test_color import settle, win  # noqa: F401  (the COLOR page's window fixture)
from test_nodes_window import color_page, grey, px, red

from pr7ve import gradekeys
from pr7ve.project import Project


def clip_of(win):
    return win.project.track("v1").clips[1]


def test_keys_on_the_color_page(win):
    color_page(win, 130)                                   # the red clip (100..159)
    win.acts["addstatickey"].trigger()                     # keys at the clip's start and at 130
    settle(win)
    assert gradekeys.frames(clip_of(win)) == [0, 30] and win.color.key_label.text() == "KEY 2/2 · STATIC"
    win.color.set_value("saturation", 0.0)                 # key 2: grey from 130 on
    settle(win)
    assert grey(px(win, 130, 0.5)) and grey(px(win, 150, 0.5)) and red(px(win, 120, 0.5))
    win.acts["prevgradekey"].trigger()                     # to key 1 (100): its grade comes into the controls
    settle(win)
    assert win._tl_frame() == 100 and win.color.key_label.text() == "KEY 1/2 · STATIC"
    assert win.color.current().get("saturation") == 1.0
    win.color.set_value("gain", (1.0, 0.5, 0.5))           # key 1 only
    settle(win)
    assert red(px(win, 120, 0.5)) and px(win, 120, 0.5)[0] > 150 and grey(px(win, 140, 0.5))
    q = Project.from_dict(win.project.to_dict())           # saved with the project
    assert len(q.track("v1").clips[1].props["grade_keys"]) == 2
    win.acts["nextgradekey"].trigger()
    settle(win)
    assert win._tl_frame() == 130 and win.color.current().get("saturation") == 0.0
    win.acts["deletegradekey"].trigger()                   # one key left: no keyframes, key 1's grade plays
    settle(win)
    assert not gradekeys.active(clip_of(win)) and red(px(win, 150, 0.5))
    win.undo()
    settle(win)
    assert gradekeys.active(clip_of(win)) and grey(px(win, 150, 0.5))
