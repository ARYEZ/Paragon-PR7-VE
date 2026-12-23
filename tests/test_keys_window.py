"""Keyframes in the real window (offscreen): the inspector's ◀ ◆ ▶, a change between keys making a key, the easing menu,
[ / ], the timeline's KEYFRAMES lane (open, click, drag, right-click), the viewer's motion path and the status line;
each checked on the frames the timeline gives and on Undo. The window's project is 1920 x 1080, frames read at 320 x 180
(1/6): a red clip at zoom 0.25 on V2 is an 80 x 45 box over the colour bands."""
import pytest
from conftest import band, close_to

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from pr7ve import keys
from pr7ve.main_window import MainWindow

RED = (255, 0, 0)


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"])])
    w.append_media("m1")
    w.edit(lambda p: p.add_track("video"), "Add track")
    v2 = w.project.video_tracks()[-1].id
    w.edit(lambda p: p.place("m2", v2, None, 0, 0, 49), "Place")
    w.red = w.project.track(v2).clips[0]
    w.tl.selected = {w.red.id}
    w.edit(lambda p: p.set_props([w.red.id], zoom=0.25), "Zoom")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def px(win, frame, x, y=90):
    return win.timeline.producer.picture(frame, 320, 180).pixel(int(x), int(y))


def red(win):
    return win.project.find(win.red.id)[1]


def knob(win, key):
    return win.inspector.knobs[("video", key)]


def click_knob(knob, which, button=Qt.MouseButton.LeftButton):
    QTest.mouseClick(knob, button, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(knob.key_x(which)), knob.height() // 2))


def drag_knob(win, key, value):
    """What a slider drag does: begin (one Undo step), then the value."""
    win.inspector.begin.emit()
    win.inspector.change.emit("video", key, value)
    win._knob_timer.stop()
    win._rebuild()


def slide(win):
    """X keys: -600 at frame 0, +600 at 40 (the box from the left of the frame to the right)."""
    win.seek(0)
    click_knob(knob(win, "x"), "key")
    drag_knob(win, "x", -600.0)
    win.seek(40)
    drag_knob(win, "x", 600.0)


def test_inspector_keys(win):
    k = knob(win, "x")
    assert k.state == "off" and not win.inspector.tags[0][2].isVisibleTo(win)
    slide(win)
    assert keys.of(red(win), "x") == ((0, -600.0, "linear"), (40, 600.0, "linear"))
    assert k.state == "on" and k.prev and not k.next
    assert win.inspector.tags[0][2].isVisibleTo(win)            # TRANSFORM: ANIMATED
    assert not win.inspector.tags[1][2].isVisibleTo(win)        # COMPOSITE isn't
    win.seek(20)
    assert k.state == "animated" and k.value == pytest.approx(0.0) and k.prev and k.next
    assert knob(win, "zoom").state == "off"
    # the picture: left at 0, the middle at 20, right at 40 (box 80 px wide, centre 160 + x / 6)
    assert close_to(px(win, 0, 60), RED) and close_to(px(win, 0, 160), band(0))
    assert close_to(px(win, 20, 160), RED)
    assert close_to(px(win, 40, 260), RED) and close_to(px(win, 40, 60), band(40))
    click_knob(k, "prev")                                       # ◀: the key before
    assert win.player.position == 0
    click_knob(k, "next")
    assert win.player.position == 40
    win.acts["prevkey"].trigger()                               # [ and ]
    assert win.player.position == 0
    win.acts["nextkey"].trigger()
    assert win.player.position == 40
    assert win.status_left.text().endswith("· 2 KEYFRAMES ON red.mp4")
    assert win.status_right.text() == "[ / ] PREVIOUS / NEXT KEYFRAME"
    win.seek(30)                                                # a change between keys makes a key there
    drag_knob(win, "x", 0.0)
    assert keys.of(red(win), "x")[1] == (30, 0.0, "linear")
    depth = len(win.history.undo_stack)
    click_knob(k, "key")                                        # ◆ on a key takes it away
    assert len(win.history.undo_stack) == depth + 1 and keys.key_at(red(win), "x", 30) is None
    win.undo()
    assert keys.key_at(red(win), "x", 30) == (30, 0.0, "linear")


def test_playhead_off_the_clip(win):
    win.seek(70)                                                # the red clip ends at 49
    click_knob(knob(win, "zoom"), "key")
    assert not keys.animated(red(win), "zoom")
    assert win.said[-1] == ("warning", "Move the playhead onto the clip to add a keyframe.")


def test_easing_menu(win):
    slide(win)
    win.seek(0)
    asked = []
    win.answers["key_menu"] = lambda payload: asked.append(payload) or "inout"
    click_knob(knob(win, "x"), "key", Qt.MouseButton.RightButton)
    assert asked[0][:2] == ("x", "linear")
    assert keys.of(red(win), "x")[0] == (0, -600.0, "inout")
    # eased: a quarter of the way it has gone 15 % (-420: box 50..130), not 25 % (-300: 70..150)
    assert close_to(px(win, 10, 55), RED)
    win.answers["key_menu"] = "delete"
    click_knob(knob(win, "x"), "key", Qt.MouseButton.RightButton)
    assert keys.of(red(win), "x") == ((40, 600.0, "linear"),)
    win.seek(20)                                                # no key at the playhead: no menu
    asked.clear()
    win.answers["key_menu"] = lambda payload: asked.append(payload)
    click_knob(knob(win, "x"), "key", Qt.MouseButton.RightButton)
    assert not asked


def test_keyframes_lane(win, qapp):
    slide(win)
    win.seek(20)
    drag_knob(win, "opacity", 50.0)                             # not animated: the whole clip
    win.seek(0)
    click_knob(knob(win, "opacity"), "key")
    tl = win.tl
    lanes = tl.lanes()
    i = lanes.index(win.project.find(win.red.id)[0])
    r = tl.clip_rect(i, red(win))
    below = tl.lane_rect(i + 1).top()
    assert tl.key_band() is None
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     tl.key_toggle_rect(r).center().toPoint())
    assert tl.keys_open == win.red.id
    band_ = tl.key_band()
    assert [x[0] for x in tl.key_rows(lanes[i], red(win))] == ["POSITION", "OPACITY"]
    r = tl.clip_rect(i, red(win))                               # the lanes share the height: all still in view
    assert band_.top() > r.bottom() and tl.lane_rect(i + 1).top() >= band_.bottom()
    assert tl.lane_rect(len(lanes) - 1).bottom() <= tl.height()
    assert tl.lane_at(band_.center().y()) is lanes[i]
    assert tl.lane_at(tl.lane_rect(i + 1).center().y()) is lanes[i + 1]
    pts = tl.key_points()
    assert sorted((label, f) for _pt, label, _ps, f in pts) == [("OPACITY", 0), ("POSITION", 0), ("POSITION", 40)]
    end = next(pt for pt, label, _ps, f in pts if label == "POSITION" and f == 40)
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end.toPoint())
    assert win.player.position == 40 and tl.key_sel == (win.red.id, "POSITION", 40)
    # the lane drawn: orange keys, the chosen one white
    img = tl.grab().toImage()
    # beside the playhead's line over it: the whitest of a few pixels (Windows' edges are softened differently)
    c = max((img.pixelColor(end.toPoint() + QPoint(dx, 0)) for dx in range(2, 6)), key=lambda q: q.green() + q.blue())
    assert c.red() > 240 and c.green() > 220 and c.blue() > 220
    start = next(pt for pt, label, _ps, f in pts if label == "POSITION" and f == 0)
    c = img.pixelColor(start.toPoint())
    assert c.red() > 240 and 90 < c.green() < 150 and c.blue() < 60
    # drag the end key from 40 to 30: one Undo step
    depth = len(win.history.undo_stack)
    to = QPointF(tl.x_of(red(win).start + 30), end.y())
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end.toPoint())
    for x in (end.x() - 5, (end.x() + to.x()) / 2, to.x()):
        QTest.mouseMove(tl, QPoint(int(x), int(end.y())))
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, to.toPoint())
    assert keys.of(red(win), "x")[-1][0] == 30
    assert len(win.history.undo_stack) == depth + 1
    half = [(a + b) / 2 for a, b in zip(RED, band(30))]        # opacity 50: half red over the bands
    assert close_to(px(win, 30, 260), half, tol=35)              # arrives at 30 now
    # right-click: the key's easing
    win.answers["key_menu"] = "out"
    start = next(pt for pt, label, _ps, f in tl.key_points() if label == "POSITION" and f == 0)
    QTest.mouseClick(tl, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, start.toPoint())
    assert keys.of(red(win), "x")[0][2] == "out"
    # closed again: the tracks below move back
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     tl.key_toggle_rect(tl.clip_rect(i, red(win))).center().toPoint())
    assert tl.keys_open is None and tl.lane_rect(i + 1).top() == pytest.approx(below)


def test_motion_path(win):
    win.seek(0)
    assert win.viewer.path is None
    slide(win)
    win.seek(20)
    pts, knots, current, key_index, count = win.viewer.path
    assert len(pts) == 41 and knots == [0, 40] and current == 20 and key_index is False and count == 2
    assert pts[0] == (960 - 600, 540) and pts[20] == pytest.approx((960, 540))
    win.seek(40)
    assert win.viewer.path[3] == 1                              # KEY 2 OF 2
    on, _knots, here = win.viewer.path_on_screen()
    r = win.viewer.picture_rect()
    assert here.x() == pytest.approx(r.left() + r.width() * (1560 / 1920))
    win.tl.selected.clear()
    win._selection_changed()
    assert win.viewer.path is None


def test_curve_editor_drags_a_key_up_and_down(win, qapp):
    """Resolve's Keyframe Curve Editor (0.186.0): a key in a one-value row dragged up changes its value; sideways it
    moves in time; POSITION (two values) only sideways."""
    assert keys.dragged_value("opacity", 50.0, -10) == 55.0           # 100 / 200 per px, up = more
    assert keys.dragged_value("opacity", 50.0, -10, fine=True) == 50.5
    assert keys.dragged_value("opacity", 99.0, -40) == 100.0          # held within its limits
    assert keys.dragged_value("volume", 0.0, 20) == -5.2
    slide(win)
    win.seek(0)
    click_knob(knob(win, "opacity"), "key")
    win.seek(30)
    drag_knob(win, "opacity", 40.0)                                    # opacity keys: 100 at 0, 40 at 30
    tl = win.tl
    i = tl.lanes().index(win.project.find(win.red.id)[0])
    QTest.mouseClick(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     tl.key_toggle_rect(tl.clip_rect(i, red(win))).center().toPoint())
    pt = next(p for p, label, _ps, f in tl.key_points() if label == "OPACITY" and f == 30)
    depth = len(win.history.undo_stack)
    p0 = pt.toPoint()                    # every move from the pressed pixel (int() and toPoint() round apart)
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p0)
    for dy in (-3, -8, -20):                                            # up 20 px: +10
        QTest.mouseMove(tl, p0 + QPoint(1, dy))
    assert tl._drag["axis"] == "value" and tl._drag["value"] == 50.0
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p0 + QPoint(1, -20))
    assert keys.of(red(win), "opacity") == ((0, 100.0, "linear"), (30, 50.0, "linear"))   # the frame unchanged
    assert len(win.history.undo_stack) == depth + 1 and win.history.steps()[-1][0] == "Keyframe value"
    win.undo()
    assert keys.of(red(win), "opacity")[-1][1] == 40.0
    # POSITION holds two values: an upward drag doesn't change them (nor the frame)
    pt = next(p for p, label, _ps, f in tl.key_points() if label == "POSITION" and f == 40)
    before = keys.of(red(win), "x")
    QTest.mousePress(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pt.toPoint())
    for dy in (-3, -8, -20):
        QTest.mouseMove(tl, QPoint(int(pt.x()), int(pt.y()) + dy))
    QTest.mouseRelease(tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                       QPoint(int(pt.x()), int(pt.y()) - 20))
    assert keys.of(red(win), "x") == before
