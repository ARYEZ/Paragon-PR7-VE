"""Local grade versions (Resolve's COLOR page): several grades per clip, one shown; read back from MLT's frames."""
import pytest

from test_color import settle, win  # noqa: F401  (the COLOR page's window fixture)
from test_nodes_window import color_page, grey, px, red

from pr7ve import versions
from pr7ve.project import EditError, Project


def clip_of(win):
    return win.project.track("v1").clips[1]


def test_versions_engine():
    from pr7ve.project import Clip
    c = Clip("c1", "m1", 0, 0, 9)
    assert versions.names(c) == ["Version 1"] and versions.current(c) == 0
    c.props.update({"saturation": 0.0})
    c.props.update(versions.create(c))                    # a copy of the shown grade
    assert versions.names(c) == ["Version 1", "Version 2"] and c.get("saturation") == 0.0
    c.props.update({"saturation": 1.5})
    c.props.update(versions.switch(c, 0))
    assert c.get("saturation") == 0.0
    c.props.update(versions.switch(c, 1))
    assert c.get("saturation") == 1.5                     # the grade kept when switching away
    c.props.update(versions.create(c, copy_grade=False))
    assert c.get("saturation") == 1.0 and versions.current(c) == 2
    c.props.update(versions.rename(c, 2, "Warm"))
    with pytest.raises(EditError):
        versions.rename(c, 0, "warm")
    c.props.update(versions.delete(c, 2))                 # the shown one: its neighbour comes in
    assert versions.names(c) == ["Version 1", "Version 2"] and c.get("saturation") == 1.5
    c.props.update(versions.delete(c, 0))
    assert versions.current(c) == 0 and c.get("saturation") == 1.5
    with pytest.raises(EditError):
        versions.delete(c, 0)
    c.props.update(versions.step(c, 1))                   # one version: stepping stays
    assert versions.current(c) == 0


def test_window_versions_render_and_undo(win):
    color_page(win)
    win.color.set_value("saturation", 0.0)                # Version 1: grey
    settle(win)
    assert grey(px(win, 130, 0.5))
    win.acts["cleanversion"].trigger()                    # Version 2: clean, the red is back
    settle(win)
    assert red(px(win, 130, 0.5))
    assert win.color.version_key.text() == "VERSION 2 · 2/2"
    win.answers["version_menu"] = 0
    win.color.version_key.click()
    settle(win)
    assert grey(px(win, 130, 0.5)) and versions.current(clip_of(win)) == 0
    win.acts["nextversion"].trigger()
    settle(win)
    assert red(px(win, 130, 0.5))
    win.answers["version_name"] = "Natural"
    win.acts["renameversion"].trigger()
    assert versions.names(clip_of(win)) == ["Version 1", "Natural"]
    q = Project.from_dict(win.project.to_dict())          # saved with the project
    assert versions.names(q.track("v1").clips[1]) == ["Version 1", "Natural"]
    win.undo()
    assert versions.names(clip_of(win)) == ["Version 1", "Version 2"]
    win.acts["deleteversion"].trigger()                   # Version 2 goes: Version 1 (grey) is shown
    settle(win)
    assert versions.names(clip_of(win)) == ["Version 1"] and grey(px(win, 130, 0.5))
