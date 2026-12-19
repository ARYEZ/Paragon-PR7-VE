"""Resolve's resizable panels: the borders between the media pool, viewer, inspector and timeline drag; the layout is
remembered, and Workspace > Reset UI Layout puts it back (uilayout.py)."""
import pytest

from pr7ve import settings, uilayout
from test_color import win  # noqa: F401 (the window with the bands clip)


@pytest.fixture(autouse=True)
def forget_layout():
    """Settings carry over between tests: a dragged layout would change later windows' viewer size."""
    yield
    settings.set("edit_layout", "")


def test_rules():
    assert uilayout.normal(None) is None and uilayout.normal("nonsense") is None
    assert uilayout.normal('{"top": [1, 2], "main": [3, 4]}') is None
    assert uilayout.normal(uilayout.dump([300, 700, 320], [500, 400])) == {"top": [300, 700, 320], "main": [500, 400]}
    top = uilayout.default_top(1600)
    assert sum(top) == 1600 and top[1] == 1600 - uilayout.POOL_W - uilayout.INSPECTOR_W
    assert uilayout.default_top(600)[1] == uilayout.VIEWER_MIN and sum(uilayout.default_top(600)) == 600
    assert sum(uilayout.default_main(900)) == 900


def _show(win):
    win.resize(1600, 1000)
    win.show()
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()


def test_dragging_a_border_resizes_the_panels_and_is_remembered(win):
    _show(win)
    pool, viewer, insp = win.edit_top.sizes()
    assert abs(pool - uilayout.POOL_W) <= 2 and abs(insp - uilayout.INSPECTOR_W) <= 2
    win.edit_top.moveSplitter(pool + 150, 1)              # the pool's right border 150 px further right
    assert win.edit_top.sizes()[0] >= pool + 140 and win.pool_frame.width() >= pool + 140
    assert win.edit_top.sizes()[1] <= viewer - 140         # the viewer gave way
    saved = uilayout.normal(settings.get("edit_layout", ""))
    assert saved and saved["top"][0] == win.edit_top.sizes()[0]
    t0, _t1 = win.edit_main.sizes()
    win.edit_main.moveSplitter(t0 - 100, 1)               # the timeline 100 px taller
    assert win.edit_main.sizes()[0] <= t0 - 90
    assert uilayout.normal(settings.get("edit_layout", ""))["main"] == win.edit_main.sizes()


def test_reset_ui_layout(win):
    _show(win)
    win.edit_top.moveSplitter(600, 1)
    win.acts["resetlayout"].trigger()
    pool, _v, insp = win.edit_top.sizes()
    assert abs(pool - uilayout.POOL_W) <= 2 and abs(insp - uilayout.INSPECTOR_W) <= 2
    assert settings.get("edit_layout", "") == ""


def test_the_pool_keeps_its_width_through_the_cut_page(win):
    _show(win)
    win.edit_top.moveSplitter(uilayout.POOL_W + 100, 1)
    wide = win.edit_top.sizes()[0]
    win.show_page("CUT")
    assert win.edit_top.indexOf(win.pool_frame) == -1
    win.show_page("EDIT")
    assert win.edit_top.indexOf(win.pool_frame) == 0
    assert abs(win.edit_top.sizes()[0] - wide) <= 2
