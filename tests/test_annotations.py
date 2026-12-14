"""Resolve's viewer Annotations (0.175.0): lines drawn on the picture are kept with the marker over the playhead and
shown while its frames play; saved with the project, undone like any edit."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from pr7ve import markers
from pr7ve.project import EditError
from test_color import win  # noqa: F401

import pytest


def drag(viewer, points):
    r = viewer.picture_rect()
    at = [QPointF(r.left() + x * r.width(), r.top() + y * r.height()) for x, y in points]
    kinds = ([QMouseEvent.Type.MouseButtonPress] + [QMouseEvent.Type.MouseMove] * (len(at) - 2)
             + [QMouseEvent.Type.MouseButtonRelease])
    for kind, pos in zip(kinds, at):
        buttons = Qt.MouseButton.NoButton if kind == QMouseEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
        QApplication.sendEvent(viewer, QMouseEvent(kind, pos, pos, Qt.MouseButton.LeftButton, buttons,
                                                   Qt.KeyboardModifier.NoModifier))


def test_strokes_in_markers(win):
    p = win.project
    at = markers.add_stroke(p, 40, [[0.1, 0.1], [0.5, 0.5]], "orange")
    assert at == 40 and markers.of(p, 40)["strokes"][0]["color"] == "orange"
    markers.add(p, 60, frames=20)
    assert markers.add_stroke(p, 70, [[0.2, 0.2], [2.0, -1.0]]) == 60            # onto the marker covering frame 70
    assert markers.of(p, 60)["strokes"][0]["pts"][1] == [1.0, 0.0]               # kept on the picture
    with pytest.raises(EditError):
        markers.add_stroke(p, 10, [[0.5, 0.5]])                                  # a dot isn't a line
    assert markers.clear_strokes(p, 65) == 1 and "strokes" not in markers.of(p, 60)
    with pytest.raises(EditError):
        markers.clear_strokes(p, 65)
    assert "strokes" not in markers.normal({"name": "x"})


def test_drawing_on_the_viewer(win):
    win.show()
    QApplication.processEvents()
    win._timeline_seek(30)
    win.acts["annotations"].trigger()
    assert win.viewer.annotating
    drag(win.viewer, [(0.2, 0.2), (0.4, 0.3), (0.6, 0.6)])
    m = markers.of(win.project, 30)
    assert m is not None and len(m["strokes"]) == 1 and len(m["strokes"][0]["pts"]) == 3
    assert win.viewer.strokes == m["strokes"]                                       # shown at once
    win._timeline_seek(80)
    QApplication.processEvents()
    win.player.show_current()
    assert win.viewer.strokes == []                                                 # not over that marker
    win.undo()
    assert 30 not in win.project.markers
    win.redo()
    win._timeline_seek(30)
    win.clear_annotations()
    assert "strokes" not in markers.of(win.project, 30)
    win.acts["annotations"].trigger()
    assert not win.viewer.annotating
