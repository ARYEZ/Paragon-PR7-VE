"""Workspace > Viewer Mode: Enhanced Viewer hides the side panels, Full Screen Viewer (Shift+F) the timeline too."""
from PySide6.QtWidgets import QApplication
from test_color import win  # noqa: F401


def settle():
    for _ in range(5):
        QApplication.processEvents()


def test_modes_hide_panels_and_grow_the_viewer(win):
    win.show()
    settle()
    normal = win.viewer.width(), win.viewer.height()
    win.acts["enhancedviewer"].trigger()
    settle()
    assert win.viewer_mode == "enhanced"
    assert win.pool_frame.isHidden() and win.insp_frame.isHidden() and not win.tl_frame.isHidden()
    assert win.viewer.width() > normal[0]
    enhanced = win.viewer.width(), win.viewer.height()
    win.acts["fullviewer"].trigger()
    settle()
    assert win.viewer_mode == "full" and win.tl_frame.isHidden()
    assert win.viewer.height() > enhanced[1]
    assert win.acts["fullviewer"].isChecked() and not win.acts["enhancedviewer"].isChecked()
    win.acts["fullviewer"].trigger()                       # the same mode again: back to normal
    settle()
    assert win.viewer_mode == "normal"
    assert not win.pool_frame.isHidden() and not win.insp_frame.isHidden() and not win.tl_frame.isHidden()


def test_a_mode_from_another_page_opens_edit(win):
    win.show_page("COLOR")
    win.acts["fullviewer"].trigger()
    assert win.page == "EDIT" and win.viewer_mode == "full"
    assert "Shift+F" in [k.toString() for k in win.acts["fullviewer"].shortcuts()]
