"""The COLOR page in a real window (offscreen), driven with the mouse where a person would: the wheels, the scrubbed
values, curves, the LUT, copy / paste and reset, the split and the scopes. Every change is checked on the frame the
viewer shows and on the frame MLT gives once the timeline is rebuilt (what renders use)."""
import json

import numpy as np
import pytest
from conftest import band, close_to, wait
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from pr7ve import grade
from pr7ve.main_window import MainWindow
from pr7ve.project import SUFFIX


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said_list = []
    w.answers["say"] = lambda kind, text: w.said_list.append(text)
    w.resize(1500, 1000)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"])])
    w.append_media("m1")                     # 0..99
    w.append_media("m2")                     # 100..159
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def centre(img):
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


def at(img, fx):
    c = img.pixelColor(int(img.width() * fx), img.height() // 2)
    return c.red(), c.green(), c.blue()


def settle(win):
    """The rebuild REBUILD_MS after the last change (run now)."""
    if win._grade_timer.isActive():
        win._grade_timer.stop()
        win._rebuild()


def mlt_px(win, frame):
    return win.timeline.producer.picture(frame, 320, 180).pixel(160, 90)[:3]


def viewer_size_px(win, frame, fx=0.5):
    """MLT's frame at the viewer's own size: FFmpeg's colour conversion differs a little between sizes (Windows)."""
    w, h = win.player.size
    return win.timeline.producer.picture(frame, w, h).pixel(int(w * fx), h // 2)[:3]


def before_px(win, fx):
    img = win.color.before_image()
    return at(img, fx)


def drag(widget, a: QPointF, b: QPointF, steps=6):
    QTest.mousePress(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a.toPoint())
    for k in range(1, steps + 1):
        p = a + (b - a) * (k / steps)
        QTest.mouseMove(widget, p.toPoint())
    QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b.toPoint())


def test_the_page_shows_the_timeline_clips(win):
    win.seek(30)
    win.acts["page_color"].trigger()                       # Shift+6
    assert win.page == "COLOR" and win.pages.currentIndex() == 2
    assert win.color.isAncestorOf(win.viewer_panel) and win.color.split_key.isVisible()
    s = win.color.strip
    assert [it[2] for it in s.items] == ["bands.mp4", "red.mp4"] and s.current == win.project.track("v1").clips[0].id
    assert [it[3] for it in s.items] == [False, False]
    assert win.status_left.text() == "CLIP 01 OF 02 · NODE 01 OF 01 · 0 GRADED"
    assert win.status_right.text() == "COPY GRADE · CTRL+C / CTRL+V"
    QTest.mouseClick(s, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(160 + 80, 40))
    assert win.player.position == 100 and win.color.current().media == "m2"       # the playhead goes to the clip
    assert win.status_left.text() == "CLIP 02 OF 02 · NODE 01 OF 01 · 0 GRADED"
    win.acts["page_edit"].trigger()
    assert win.viewer.split is None and not win.color.split_key.isVisible()


def test_gain_wheel_drag_previews_then_renders(win):
    win.seek(130)                                          # the red clip
    win.acts["page_color"].trigger()
    base = mlt_px(win, 130)
    w = win.color.wheels["gain"]
    d = w.disc()
    target = d.center() + QPointF(*[v * d.width() / 2 * 0.8 for v in (grade.hue_point("CY")[0],
                                                                       -grade.hue_point("CY")[1])])
    drag(w, d.center(), target)                            # towards cyan: red down, green and blue up
    clip = win.project.track("v1").clips[1]
    r, g, b = clip.get("gain")
    assert r < 0.9 and g > 1.05 and abs(g - b) < 3e-3         # (the drag ends on a whole pixel of the disc)
    assert win._grade_timer.isActive() and win.color.preview is not None
    shown = centre(win.viewer.image)
    assert shown[0] < base[0] - 20, (shown, base)          # the preview, before any rebuild
    settle(win)
    assert win.color.preview is None
    want = tuple(round(x * 255) for x in grade.run(grade.of(clip), np.array([base], np.float32) / 255)[0])
    assert close_to(mlt_px(win, 130), want, 6)             # MLT's frame: the same numbers as the preview's
    assert close_to(centre(win.viewer.image), viewer_size_px(win, 130), 3)        # the viewer shows the rebuilt one
    assert [it[3] for it in win.color.strip.items] == [False, True]
    assert "GRADED" in win.status_left.text() and "1 GRADED" in win.status_left.text()
    win.undo()                                             # the whole drag is one step
    assert tuple(win.project.track("v1").clips[1].get("gain")) == (1.0, 1.0, 1.0)
    assert close_to(mlt_px(win, 130), base, 3)


def test_master_slider_and_double_click_reset(win):
    win.seek(30)
    win.acts["page_color"].trigger()
    w = win.color.wheels["lift"]
    bar = w.bar()
    drag(w, QPointF(bar.center().x(), bar.center().y()), QPointF(bar.left() + bar.width() * 0.8, bar.center().y()))
    lift = win.project.track("v1").clips[0].get("lift")
    assert lift[0] == lift[1] == lift[2] and 0.25 < lift[0] < 0.35            # master only: no colour
    QTest.mouseDClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, bar.center().toPoint())
    settle(win)
    assert tuple(win.project.track("v1").clips[0].get("lift")) == (0.0, 0.0, 0.0)


def test_scrubbed_values(win):
    win.seek(130)
    win.acts["page_color"].trigger()
    s = win.color.scrubs["saturation"]
    drag(s, QPointF(50, 14), QPointF(0, 14), steps=5)       # 50 px left: less saturated
    settle(win)
    sat = win.project.track("v1").clips[1].get("saturation")
    assert sat == pytest.approx(0.9, abs=1e-6)
    QTest.mouseDClick(s, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(40, 14))
    settle(win)
    assert win.project.track("v1").clips[1].get("saturation") == 1.0
    t = win.color.scrubs["temperature"]
    drag(t, QPointF(10, 14), QPointF(110, 14), steps=4)     # warmer
    settle(win)
    assert win.project.track("v1").clips[1].get("temperature") == pytest.approx(1000)


def test_curves_and_the_split(win):
    win.seek(30)
    win.acts["page_color"].trigger()
    base = mlt_px(win, 30)
    cv = win.color.curves
    a = cv.area()
    p = cv._to_px(0.5, 0.5)
    drag(cv, p, cv._to_px(0.5, 0.2))                       # a point at the middle, pulled down: darker
    pts = win.project.track("v1").clips[0].get("curve_y")
    assert len(pts) == 1 and abs(pts[0][0] - 0.5) < 0.01 and abs(pts[0][1] - 0.2) < 0.02
    settle(win)
    after = mlt_px(win, 30)
    assert sum(after) < sum(base) - 60, (after, base)
    win.color.split_key.click()                            # Shift+W
    assert win.viewer.split == 0.5
    img = win.viewer.image
    left, right = before_px(win, 0.25), viewer_size_px(win, 30, 0.75)
    assert sum(right) < sum(left) - 60                                       # before | after
    assert close_to(at(img, 0.25), left, 3) and close_to(at(img, 0.75), right, 3)
    win.color.split_key.click()
    assert win.viewer.split is None and close_to(at(win.viewer.image, 0.25), viewer_size_px(win, 30, 0.25), 3)
    QTest.mouseDClick(cv, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, cv._to_px(*pts[0]).toPoint())
    settle(win)
    assert not win.project.track("v1").clips[0].get("curve_y")
    assert a.width() > 0


def test_copy_paste_previous_and_reset(win):
    win.seek(30)
    win.acts["page_color"].trigger()
    win.color.set_value("gain", (1.2, 1.0, 0.8))
    win.color.set_value("saturation", 1.3)
    settle(win)
    win.acts["copy"].trigger()                             # Ctrl+C (the grade on COLOR)
    win.color.choose(win.project.track("v1").clips[1].id)
    win.acts["paste"].trigger()                            # Ctrl+V
    red = win.project.track("v1").clips[1]
    assert tuple(red.get("gain")) == (1.2, 1.0, 0.8) and red.get("saturation") == 1.3
    assert win.status_left.text() == "CLIP 02 OF 02 · NODE 01 OF 01 · 2 GRADED"
    win.acts["resetgrade"].trigger()                       # Shift+Home
    assert grade.neutral(grade.of(win.project.track("v1").clips[1]))
    win.acts["previousgrade"].trigger()                    # "=": the clip before's grade
    assert tuple(win.project.track("v1").clips[1].get("gain")) == (1.2, 1.0, 0.8)
    win.undo()
    assert grade.neutral(grade.of(win.project.track("v1").clips[1]))


def test_lut_choice_save_and_open(win, tmp_path):
    from test_grade import write_cube
    swap = write_cube(tmp_path / "Swap look.cube", 9, lambda r, g, b: (b, g, r))
    win.seek(130)
    win.acts["page_color"].trigger()
    combo = win.color.lut_combo
    win.answers["lut_file"] = swap
    combo.activated.emit(combo.count() - 1)                # "Choose a .cube file…"
    assert win.project.track("v1").clips[1].get("lut") == swap
    assert close_to(mlt_px(win, 130), (0, 0, 255), 30)     # red through the swap: blue
    assert combo.currentText() == "Swap look.cube"
    bad = tmp_path / "bad.cube"
    bad.write_text("LUT_3D_SIZE 3\n0 0 0\n")
    win.answers["lut_file"] = str(bad)
    combo.activated.emit(combo.count() - 1)
    assert "can't be used" in win.said_list[-1] and win.project.track("v1").clips[1].get("lut") == swap
    path = tmp_path / ("graded" + SUFFIX)
    win.answers["save_path"] = str(path)
    assert win.save_as()
    saved = json.loads(path.read_text())
    clip = saved["tracks"][0]["clips"][1]
    assert clip["props"]["lut"] == swap
    win.answers["open_path"] = str(path)
    win.answers["unsaved"] = "discard"
    win.open_project()
    win.seek(130)
    assert close_to(mlt_px(win, 130), (0, 0, 255), 30)     # reopened: still graded
    import os
    os.remove(swap)
    win.edit(lambda p: None, "nothing")                    # a rebuild with the LUT gone
    assert close_to(mlt_px(win, 130), (255, 0, 0), 30)     # plays ungraded...
    win.show_page("COLOR")
    assert win.viewer_info.text() == "LUT NOT FOUND: Swap look.cube"     # ...and says why


def test_scopes_follow_the_viewer(win):
    win.seek(130)
    win.acts["page_color"].trigger()
    sc = win.color.scopes
    for mode in ("waveform", "parade", "histogram", "vector"):
        win.color.scope_keys[mode].click()
        assert sc.mode == mode and sc.rgb is not None
        img = sc.grab().toImage()
        assert not img.isNull()
    xy = grade.vector_xy(sc.rgb).mean(axis=0)
    hx, hy = grade.hue_point("R")
    assert xy[0] * hx + xy[1] * hy > 0.5                   # the red clip sits towards the R target
    win.color.set_value("saturation", 0.0)
    settle(win)
    assert np.abs(grade.vector_xy(sc.rgb)).max() < 0.08    # no saturation: the trace collapses to the centre


def test_parade_counts_each_channel_by_column():
    rgb = np.zeros((4, 3, 3), np.float32)
    rgb[:, 0] = (1.0, 0.0, 0.5)                            # column 0: R full, G black, B half
    rgb[:, 2] = (0.25, 0.25, 0.25)
    c = grade.parade(rgb, 5)
    assert c.shape == (3, 5, 3) and c.sum() == 3 * 4 * 3
    assert c[0, 4, 0] == 4 and c[1, 0, 0] == 4 and c[2, 2, 0] == 4
    assert all(c[ch, 1, 2] == 4 for ch in range(3))        # a grey stands at one height in all three panes


def test_parade_scope_on_a_red_clip(win):
    win.seek(130)                                          # red.mp4
    win.acts["page_color"].trigger()
    sc = win.color.scopes
    win.color.scope_keys["parade"].click()
    assert sc.mode == "parade" and grade_setting() == "parade"
    img = sc._image(300, 120)
    def lit(x0, x1, y0, y1):
        a = np.array([[img.pixelColor(x, y).alpha() for x in range(x0, x1, 5)] for y in range(y0, y1)])
        return a.max()
    assert lit(10, 90, 0, 12) > 150 and lit(10, 90, 60, 120) < 40          # R: the trace at the top
    assert lit(110, 190, 108, 120) > 150 and lit(110, 190, 0, 60) < 40     # G and B: at black
    assert lit(210, 290, 108, 120) > 150 and lit(210, 290, 0, 60) < 40


def grade_setting():
    from pr7ve import settings
    return settings.get("scope", "")
