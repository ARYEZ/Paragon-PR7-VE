"""The viewer's on-screen Transform control (0.160.0): the box follows Zoom / Position / Rotation (and keyframes),
presses find a corner or the inside, drags give the inspector's values, and a dragged clip renders where the box
said: its middle pixel lands on the box's middle."""
import math

from PySide6.QtCore import QPointF

from pr7ve import build, keys, onscreen
from pr7ve.project import Project
from test_composite import near, pics, stack  # noqa: F401  (pics is a fixture)

W, H = 320, 180


def test_box_follows_the_transform(eng, pics):
    p, c = stack(eng, pics, "normal")
    corners, centre = onscreen.box(c, 30, W, H)
    assert centre == (160, 90) and corners[0] == (0, 0) and corners[2] == (320, 180)
    c.props.update(zoom=0.5, x=40, y=20)
    corners, centre = onscreen.box(c, 30, W, H)
    assert centre == (200, 70) and corners[0] == (120, 25) and corners[2] == (280, 115)
    c.props.update(zoom=1.0, x=0, y=0, rotation=90)
    corners, _ = onscreen.box(c, 30, W, H)
    assert all(math.isclose(a, b, abs_tol=1e-6) for a, b in zip(corners[0], (70, 250)))   # top-left swung down
    c.props["rotation"] = 0
    keys.put(c, "x", 0, 0.0)
    keys.put(c, "x", 24, 48.0)
    assert onscreen.box(c, 25 + 12, W, H)[1][0] == 160 + 24      # half way between the keys


def test_hits_and_drags():
    corners = [(0, 0), (100, 0), (100, 50), (0, 50)]
    assert onscreen.hit(corners, (2, 3)) == "corner0" and onscreen.hit(corners, (99, 48)) == "corner2"
    assert onscreen.hit(corners, (50, 25)) == "move" and onscreen.hit(corners, (150, 25)) is None
    start = {"zoom": 1.0, "x": 10.0, "y": 5.0}
    assert onscreen.dragged(start, "move", (50, 25), (12, -8), (50, 25)) == {"x": 22, "y": 13}
    assert onscreen.dragged(start, "corner2", (100, 50), (100, 50), (50, 25)) == {"zoom": 3.0}
    assert onscreen.dragged(start, "corner2", (100, 50), (-49, -24), (50, 25)) == {"zoom": 0.1}


def test_a_dragged_clip_renders_where_the_box_is(eng, pics):
    p, c = stack(eng, pics, "normal")
    c.props.update(**onscreen.dragged({"zoom": 1.0, "x": 0, "y": 0}, "corner2", (320, 180), (-160, -90), (160, 90)))
    c.props.update(**onscreen.dragged({"zoom": c.get("zoom"), "x": 0, "y": 0}, "move", (160, 90), (60, -30),
                                      (160, 90)))
    corners, (cx, cy) = onscreen.box(c, 35, W, H)
    pic = build.Timeline(eng, p).producer.picture(35)
    assert near(pic.pixel(int(cx), int(cy))[:3], (255, 128, 64))
    assert near(pic.pixel(int(corners[0][0]) - 4, int(corners[0][1]) + 10)[:3], (128, 128, 128))
    assert near(pic.pixel(int(corners[2][0]) - 4, int(corners[2][1]) - 4)[:3], (255, 128, 64))


# ---------------------------------------------------------------------------------------------------- in the window
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from pr7ve import settings  # noqa: E402
from test_color import win  # noqa: E402,F401  (the window fixture)


def drag(viewer, a, b):
    QTest.mousePress(viewer, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a.toPoint())
    QTest.mouseMove(viewer, ((a + b) / 2).toPoint())
    QTest.mouseMove(viewer, b.toPoint())
    QTest.mouseRelease(viewer, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b.toPoint())


def test_dragging_in_the_viewer_moves_and_scales_the_clip(win):
    v, p = win.viewer, win.project
    clip = p.tracks[0].clips[0]
    win.tl.selected = {clip.id}
    win._selection_changed()
    win.player.seek(20)
    assert v.xform is None                                   # off until View > On-Screen Transform
    win.acts["onscreen"].trigger()
    assert settings.get("onscreen_transform") == "1" and v.xform is not None
    steps = len(win.history.steps())
    mid = v.from_project(p.width / 2, p.height / 2)
    k = v.picture_rect().width() / p.width                   # screen px per project px
    tol = max(2.0, 1.5 / k)                                  # the mouse moves in whole screen pixels
    drag(v, mid, mid + QPointF(100 * k, 50 * k))
    assert abs(clip.get("x") - 100) <= tol and abs(clip.get("y") + 50) <= tol    # right and down = Y down
    assert len(win.history.steps()) == steps + 1             # one Undo step for the drag
    corner = v.from_project(*v.xform[2])
    centre_px = v.from_project(*onscreen.box(clip, 20, p.width, p.height)[1])
    drag(v, corner, centre_px + (corner - centre_px) * 0.5)  # halfway to the middle: half the size
    assert abs(clip.get("zoom") - 0.5) < 0.02
    win.undo()
    clip = win.project.find(clip.id)[1]                      # Undo brings back a copy of the project
    assert clip.get("zoom") == 1.0 and abs(clip.get("x") - 100) <= tol
    win.acts["onscreen"].trigger()
    assert v.xform is None and settings.get("onscreen_transform") == "0"


def test_crop_box_and_edges(eng, pics):
    p, c = stack(eng, pics, "normal")
    c.props.update(crop_l=40, crop_b=20)
    corners = onscreen.crop_box(c, 30, W, H)
    assert corners[0] == (40, 0) and corners[2] == (320, 160)
    h = onscreen.edge_handles(corners)
    assert h["left"] == (40, 80) and h["bottom"] == (180, 160)
    assert onscreen.crop_hit(corners, (41, 82)) == "left" and onscreen.crop_hit(corners, (200, 161)) == "bottom"
    assert onscreen.crop_hit(corners, (160, 80)) is None
    start = {"crop_l": 40.0, "crop_r": 0.0, "crop_t": 0.0, "crop_b": 20.0}
    assert onscreen.crop_dragged(start, "left", (30, 5), 1.0, 0, W, H) == {"crop_l": 70.0}
    assert onscreen.crop_dragged(start, "bottom", (0, -40), 0.5, 0, W, H) == {"crop_b": 100.0}    # half size: x2
    assert onscreen.crop_dragged(start, "left", (-100, 0), 1.0, 0, W, H) == {"crop_l": 0.0}
    assert onscreen.crop_dragged(start, "right", (-400, 0), 1.0, 0, W, H) == {"crop_r": 279.0}    # stops at left
    # turned a quarter: dragging the screen's "up" moves the picture's left edge inward
    assert onscreen.crop_dragged(start, "left", (0, -30), 1.0, 90, W, H) == {"crop_l": 70.0}
    c.props.update(zoom=0.5, rotation=90)
    left = onscreen.edge_handles(onscreen.crop_box(c, 30, W, H))["left"]
    assert abs(left[1] - (90 + (160 - 40) * 0.5)) < 1e-6          # the left edge now sits below the middle


def test_crop_overlay_in_the_window(win):
    v, p = win.viewer, win.project
    clip = p.tracks[0].clips[0]
    win.tl.selected = {clip.id}
    win._selection_changed()
    win.player.seek(20)
    win.acts["onscreen_crop"].trigger()
    assert v.xform_kind == "crop" and v.xform is not None and not win.acts["onscreen"].isChecked()
    k = v.picture_rect().width() / p.width
    left = v.from_project(*onscreen.edge_handles(v.xform)["left"])
    drag(v, left, left + QPointF(60 * k, 0))
    assert abs(clip.get("crop_l") - 60) <= 2
    assert settings.get("onscreen_crop") == "1"
    win.acts["onscreen"].trigger()                             # Transform takes over: one overlay at a time
    assert v.xform_kind == "transform" and not win.acts["onscreen_crop"].isChecked()
