"""Grade memories (Resolve's COLOR page Memories): Alt+1..8 saves the current clip's whole grade as memory A..H,
Ctrl+1..8 loads it onto the current clip, and the rendered frame really takes the grade. Off COLOR those keys still
cut multicam angles; memories are saved with the project and each save / load is one Undo step."""
from test_color import mlt_px, settle, win  # noqa: F401  (fixture)

from pr7ve import memories
from pr7ve.project import Project


def grey(px, tol=6):
    return max(px) - min(px) <= tol


def test_save_and_load_a_memory(win):
    win.acts["page_color"].trigger()
    bands, red = win.project.track("v1").clips
    win.color.choose(red.id)
    win.edit(lambda p: p.find(red.id)[1].props.update({"saturation": 0.0}), "Grey")
    settle(win)
    assert grey(mlt_px(win, 120))
    win.acts["angle1v"].trigger()                               # Alt+1 on COLOR: Save Memory A
    assert memories.filled(win.project) == ["A"]
    assert win.project.memories["A"]["saturation"] == 0.0

    win.color.choose(bands.id)
    win.seek(10)
    assert not grey(mlt_px(win, 10))
    win.acts["angle1"].trigger()                                # Ctrl+1: Load Memory A onto the bands
    settle(win)
    assert win.project.track("v1").clips[0].get("saturation") == 0.0
    assert grey(mlt_px(win, 10))                                # the render takes it
    win.undo()                                                  # one Undo step
    settle(win)
    assert not grey(mlt_px(win, 10)) and memories.filled(win.project) == ["A"]

    win.acts["angle2"].trigger()                                # Ctrl+2: memory B is empty
    assert "Memory B is empty" in win.said_list[-1]

    q = Project.from_dict(win.project.to_dict())                # saved with the project
    assert q.memories["A"]["saturation"] == 0.0


def test_off_the_color_page_the_keys_cut_angles(win):
    win.seek(10)
    win.acts["angle1"].trigger()                                # EDIT: the multicam cut, as before
    assert "multicam" in win.said_list[-1]
    assert win.project.memories == {}
