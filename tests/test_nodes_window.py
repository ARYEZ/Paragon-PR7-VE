"""The COLOR page's nodes and power windows in a real window (offscreen): Alt+S, a window from the palette, dragged on
the viewer, switched off with Ctrl+D, copied to another clip; every result read back from MLT's own frame."""

from conftest import close_to
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from test_color import settle, win  # noqa: F401  (the COLOR page's window fixture)

from pr7ve import nodes


def px(win, frame, fx, fy=0.5):
    return win.timeline.producer.picture(frame, 320, 180).pixel(int(320 * fx), int(180 * fy))[:3]


def grey(c, tol=30):
    return max(c) - min(c) <= tol


def red(c):
    return c[0] > 150 and c[1] < 80 and c[2] < 80


def color_page(win, frame=130):
    win.seek(frame)                                        # the red clip (100..159)
    win.acts["page_color"].trigger()
    return win.project.track("v1").clips[1]


def test_serial_node_keeps_node_one(win):
    clip = color_page(win)
    win.color.set_value("gain", (1.1, 1.0, 1.0))           # node 01's grade
    settle(win)
    win.acts["addnode"].trigger()                          # Alt+S
    assert win.color.node == 1 and len(win.color.node_strip.items) == 2
    assert "NODE 02 OF 02" in win.status_left.text()
    win.color.scrubs["saturation"].set_value(0)
    win.color.set_value("saturation", 0.0)                 # on node 02
    clip = win.project.track("v1").clips[1]
    assert clip.get("saturation") == 1.0 and clip.get("nodes")[0]["grade"]["saturation"] == 0.0
    assert tuple(clip.get("gain")) == (1.1, 1.0, 1.0)
    assert grey(win.color.preview.pixelColor(10, 10).getRgb()[:3])          # the preview before the rebuild
    settle(win)
    assert grey(px(win, 130, 0.5))                         # MLT: node 02 took the colour out
    assert [it[1] for it in win.color.node_strip.items] == [True, True]
    win.color.choose_node(0)
    assert abs(win.color.scrubs["saturation"].value - 1.0) < 1e-9          # the controls show node 01 again
    win.acts["togglenode"].trigger()                       # Ctrl+D on node 01: refused, said
    assert any("can't be switched off" in t for t in win.said_list)
    win.color.choose_node(1)
    win.acts["togglenode"].trigger()                       # node 02 off: the picture passes through it
    settle(win)
    assert red(px(win, 130, 0.5))
    assert win.color.node_strip.items[1][0] is False
    win.undo()                                             # on again
    settle(win)
    assert grey(px(win, 130, 0.5))
    win.answers["node_menu"] = "delete"
    win.color.node_menu(1)
    settle(win)
    assert not win.project.track("v1").clips[1].get("nodes") and red(px(win, 130, 0.5))


def test_power_window_limits_the_correction_and_follows_a_drag(win):
    color_page(win)
    win.color.set_value("saturation", 0.0)
    settle(win)
    assert grey(px(win, 130, 0.5)) and grey(px(win, 130, 0.05))
    win.color.shape_keys["circle"].click()                 # a circle in the middle: outside it is untouched
    settle(win)
    w = nodes.window_of(win.project.track("v1").clips[1].get("window"))
    assert w["shape"] == "circle" and abs(w["x"] - 0.5) < 1e-9
    assert grey(px(win, 130, 0.5)) and red(px(win, 130, 0.05))
    assert win.viewer.window is not None and win.viewer.window[1] is True  # the outline over the viewer
    r = win.viewer.picture_rect()
    a = QPointF(r.center())
    b = a + QPointF(r.width() * 0.3, 0)
    QTest.mousePress(win.viewer, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a.toPoint())
    for k in range(1, 7):
        QTest.mouseMove(win.viewer, (a + (b - a) * (k / 6)).toPoint())
    QTest.mouseRelease(win.viewer, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b.toPoint())
    w = nodes.window_of(win.project.track("v1").clips[1].get("window"))
    assert abs(w["x"] - 0.8) < 0.02 and abs(w["y"] - 0.5) < 0.02
    assert abs(win.color.window_scrubs["x"].value - w["x"]) < 1e-9
    settle(win)
    assert red(px(win, 130, 0.45)) and grey(px(win, 130, 0.8))
    win.color.invert_key.click()                           # INVERT: now everything but the circle
    settle(win)
    assert grey(px(win, 130, 0.45)) and red(px(win, 130, 0.8))
    win.undo()
    win.undo()                                             # the whole drag was one step
    settle(win)
    assert abs(nodes.window_of(win.project.track("v1").clips[1].get("window"))["x"] - 0.5) < 1e-9
    win.color.shape_keys[""].click()                       # NONE: the whole picture again
    settle(win)
    assert grey(px(win, 130, 0.05)) and win.viewer.window is None


def test_polygon_point_drag_and_copy_to_another_clip(win):
    color_page(win)
    win.color.set_value("saturation", 0.0)
    win.color.shape_keys["polygon"].click()
    settle(win)
    w = nodes.window_of(win.project.track("v1").clips[1].get("window"))
    assert len(w["points"]) == 4
    r = win.viewer.picture_rect()
    x0, y0 = w["points"][1]
    a = QPointF(r.left() + x0 * r.width(), r.top() + y0 * r.height())
    b = a + QPointF(r.width() * 0.2, 0)
    QTest.mousePress(win.viewer, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a.toPoint())
    QTest.mouseMove(win.viewer, b.toPoint())
    QTest.mouseRelease(win.viewer, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b.toPoint())
    moved = nodes.window_of(win.project.track("v1").clips[1].get("window"))["points"]
    assert abs(moved[1][0] - (x0 + 0.2)) < 0.02 and moved[0] == w["points"][0]   # only that corner moved
    win.acts["copy"].trigger()                             # Copy Grade (Ctrl+C on COLOR)
    win.color.choose(win.project.track("v1").clips[0].id)
    win.acts["paste"].trigger()
    first = win.project.track("v1").clips[0]
    assert nodes.window_of(first.get("window"))["points"] == moved and first.get("saturation") == 0.0
    win.acts["resetgrade"].trigger()                       # Shift+Home: grade, window and nodes all go
    first = win.project.track("v1").clips[0]
    assert nodes.simple(first) and nodes.neutral(first)


def test_page_change_hides_the_window_outline(win):
    color_page(win)
    win.color.shape_keys["circle"].click()
    assert win.viewer.window is not None
    win.acts["page_edit"].trigger()
    assert win.viewer.window is None
    win.acts["page_color"].trigger()
    assert win.viewer.window is not None
