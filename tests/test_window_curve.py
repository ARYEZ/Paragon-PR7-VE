"""Resolve's Curve power window (0.318.0): a smooth closed curve through the points (Catmull-Rom), dragged point by
point like the polygon, rendered through MLT's shape filter as every window is."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from test_color import settle, win  # noqa: F401
from test_nodes_window import color_page, grey, px, red

from pr7ve import nodes

SQUARE = ((0.35, 0.3), (0.65, 0.3), (0.65, 0.7), (0.35, 0.7))


def test_the_curve_goes_through_its_points():
    pts = nodes.curve_points(SQUARE)
    assert len(pts) == 4 * nodes.CURVE_STEPS
    for i, p in enumerate(SQUARE):
        assert pts[i * nodes.CURVE_STEPS] == p
    assert min(y for _x, y in pts) < 0.3 - 0.02                 # it bulges out between the corners


def test_rounder_than_the_polygon():
    poly = {**nodes.WINDOW, "shape": "polygon", "points": SQUARE, "soft": 0.0}
    curve = {**poly, "shape": "curve"}
    mp, mc = nodes.mask(poly, 320, 180), nodes.mask(curve, 320, 180)
    assert mp[90, 160] == mc[90, 160] == 1.0                    # the middle: inside both
    edge = (int(0.28 * 180), 160)                               # just above the top edge's middle
    assert mp[edge] == 0.0 and mc[edge] == 1.0
    assert nodes.outline(curve, 320, 180) == nodes.curve_points(SQUARE)
    assert nodes.window_of({"shape": "curve", "points": ()})["points"] == nodes.POLYGON


def test_curve_window_on_the_page(win):  # noqa: F811
    color_page(win)
    win.color.set_value("saturation", 0.0)
    win.color.shape_keys["polygon"].click()
    win.color.shape_keys["curve"].click()                       # the polygon's points kept
    settle(win)
    w = nodes.window_of(win.project.track("v1").clips[1].get("window"))
    assert w["shape"] == "curve" and w["points"] == nodes.POLYGON
    outline, closed, handles, _centre = win.viewer.window
    assert len(outline) == 4 * nodes.CURVE_STEPS and closed and handles == list(nodes.POLYGON)
    assert grey(px(win, 130, 0.5)) and red(px(win, 130, 0.05))
    r = win.viewer.picture_rect()
    x0, y0 = w["points"][1]
    a = QPointF(r.left() + x0 * r.width(), r.top() + y0 * r.height())
    b = a + QPointF(r.width() * 0.25, 0)
    QTest.mousePress(win.viewer, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a.toPoint())
    QTest.mouseMove(win.viewer, b.toPoint())
    QTest.mouseRelease(win.viewer, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b.toPoint())
    moved = nodes.window_of(win.project.track("v1").clips[1].get("window"))["points"]
    assert abs(moved[1][0] - (x0 + 0.25)) < 0.02 and moved[0] == w["points"][0]
    settle(win)
    assert grey(px(win, 130, 0.85, 0.35))                       # the dragged point pulled the curve out there
