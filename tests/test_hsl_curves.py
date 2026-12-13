"""Resolve's flat curves (Hue vs Hue / Sat / Lum, Lum vs Sat, Sat vs Sat): the grade maths, the LUT MLT plays, and the
COLOR page's Curves palette menu driven with the mouse. Renders are read back from MLT."""
import numpy as np
import pytest
from conftest import close_to
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import build, grade
from pr7ve.project import Project
from test_color import drag, mlt_px, settle, win  # noqa: F401  (the window fixture)


def run(g, *colours):
    out = grade.run(g, np.array(colours, np.float32) / 255.0)
    return [tuple(int(round(x * 255)) for x in c) for c in out]


def chroma(c):
    return max(c) - min(c)


def test_flat_tables_wrap_round_for_hue_and_stay_flat_otherwise():
    t = grade.flat_table([(0.1, 0.9), (0.6, 0.2)], periodic=True, n=1001)
    assert abs(t[100] - 0.9) < 1e-3 and abs(t[600] - 0.2) < 1e-3
    assert abs(t[0] - t[1000]) < 1e-3                              # red sits at both ends of a hue curve
    assert t.max() <= 0.9 + 1e-6 and t.min() >= 0.2 - 1e-6         # never past its points
    t = grade.flat_table([(0.5, 1.0)], n=1001)                     # luma / saturation: ends stay at 0.5
    assert abs(t[0] - 0.5) < 1e-6 and abs(t[1000] - 0.5) < 1e-6 and abs(t[500] - 1.0) < 1e-6
    assert np.allclose(grade.flat_table([], True, 11), 0.5)


def test_neutral_and_normal_know_the_flat_curves():
    assert grade.neutral({"curve_hue_sat": [[0.3, 0.5], [0.7, 0.5]]})            # on the middle line: no change
    assert grade.lut_file({"curve_hue_sat": [[0.3, 0.5]]}) is None
    g = grade.normal({"curve_lum_sat": [[0.7, 0.2], [0.1, 0.6]]})                  # lists from a saved file
    assert g["curve_lum_sat"] == ((0.1, 0.6), (0.7, 0.2))
    assert not grade.neutral(g)
    assert grade.key({"curve_hue_hue": [(0.2, 0.6)]}) != grade.key({"curve_hue_hue": [(0.2, 0.7)]})


def test_hue_vs_hue_turns_one_colour_and_keeps_its_luma():
    # red's hue (0) pushed up a twelfth of the range = 30 degrees towards yellow; cyan (0.5) left where it is
    g = {"curve_hue_hue": [(0.02, 0.5 + 1 / 12), (0.5, 0.5), (0.98, 0.5 + 1 / 12)]}
    red, cyan, grey = run(g, (255, 0, 0), (0, 255, 255), (128, 128, 128))
    assert red[0] > red[1] > 20 and red[2] < 5                                     # orange
    hue = grade.hsv_parts(np.array([red], np.float32) / 255)[0][0]
    assert 0.06 < hue < 0.1, hue
    luma = lambda c: float(np.dot(np.array(c) / 255, grade.LUMA))                  # noqa: E731
    assert abs(luma(red) - luma((255, 0, 0))) < 0.01
    assert close_to(cyan, (0, 255, 255), 2) and grey == (128, 128, 128)


def test_hue_vs_sat_and_hue_vs_lum_touch_only_their_hue():
    g = {"curve_hue_sat": [(0.02, 0.0), (0.33, 0.5), (0.67, 0.5), (0.98, 0.0)]}  # reds lose their colour
    red, blue, grey = run(g, (255, 0, 0), (0, 0, 255), (90, 90, 90))
    assert chroma(red) < 6 and abs(red[0] - 54) <= 3                               # grey at red's own luma
    assert close_to(blue, (0, 0, 255), 2) and grey == (90, 90, 90)
    g = {"curve_hue_sat": [(0.67, 1.0), (0.33, 0.5), (0.98, 0.5)]}                  # blues doubled
    (pale,) = run(g, (100, 100, 180))
    assert chroma(pale) > 140
    g = {"curve_hue_lum": [(0.02, 1.0), (0.33, 0.5), (0.67, 0.5), (0.98, 1.0)]}  # reds brighter, greys not
    red, grey, blue = run(g, (200, 0, 0), (90, 90, 90), (0, 0, 200))
    assert red[0] > 230 and red[1] > 30 and grey == (90, 90, 90) and close_to(blue, (0, 0, 200), 2)


def test_lum_vs_sat_and_sat_vs_sat():
    g = {"curve_lum_sat": [(0.0, 0.0), (0.5, 0.5), (1.0, 0.5)]}                     # colour out of the shadows
    dark, light = run(g, (60, 20, 20), (240, 200, 200))
    assert chroma(dark) < 12 and chroma(light) >= 38
    g = {"curve_sat_sat": [(0.0, 0.5), (1.0, 0.0)]}                                 # strong colours toned down most
    strong, weak = run(g, (255, 0, 0), (140, 120, 120))
    assert chroma(strong) < 10 and chroma(weak) > 12


def test_sat_vs_lum_darkens_strong_colours_and_keeps_their_hue():
    g = {"curve_sat_lum": [(0.0, 0.5), (1.0, 0.0)]}                                 # full colour one stop down
    strong, weak, grey = run(g, (200, 40, 40), (130, 110, 110), (90, 90, 90))
    assert grey == (90, 90, 90)                                                     # the curve's left end is flat
    assert strong[0] < 120 and abs(strong[0] / max(strong[1], 1) - 5) < 0.6       # darker, same hue / saturation
    assert weak[0] > 110                                                            # little colour, little change
    g = {"curve_sat_lum": [(0.0, 0.75), (1.0, 0.75)]}                               # every colour up half a stop
    (grey,) = run(g, (90, 90, 90))
    assert 120 <= grey[0] <= 135


def test_mlt_plays_the_flat_curves(eng, media):
    """The curves go into the clip's 3D LUT: MLT's frame is grade.run's colour."""
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    c, _ = p.place("m1", "v1", "a1", 0, 0, 59)
    g = {"curve_hue_sat": ((0.02, 0.1), (0.5, 0.5), (0.98, 0.1))}
    p.set_props([c.id], **g)
    tl = build.Timeline(eng, p)
    assert not tl.problems
    src = build.Timeline(eng, p, ungraded={c.id}).producer.picture(20).pixel(160, 90)[:3]
    got = tl.producer.picture(20).pixel(160, 90)[:3]
    (want,) = run(g, src)
    assert close_to(got, want, 6) and chroma(got) < chroma(src) / 3, (src, got, want)
    assert p.to_dict() == Project.from_dict(p.to_dict()).to_dict()                  # saved and read back


def test_the_curves_menu_on_the_color_page(win):  # noqa: F811
    win.seek(130)                                          # red.mp4
    win.acts["page_color"].trigger()
    page, cv = win.color, win.color.curves
    base = mlt_px(win, 130)
    assert chroma(base) > 200
    assert [page.curve_mode.itemText(i) for i in range(page.curve_mode.count())] == \
        ["CUSTOM", "HUE VS HUE", "HUE VS SAT", "HUE VS LUM", "LUM VS SAT", "SAT VS SAT", "SAT VS LUM"]
    page.set_curve_mode("HS")
    assert cv.channel == "HS" and cv.key() == "curve_hue_sat"
    assert not any(b.isVisible() for b in page.curve_keys.values())             # Y / R / G / B only on CUSTOM
    QTest.mouseClick(cv, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, cv._to_px(0.5, 0.9).toPoint())
    clip = win.project.track("v1").clips[1]
    assert [tuple(round(v, 2) for v in pt) for pt in clip.get("curve_hue_sat")] == [(0.5, 0.5)]   # on the curve
    drag(cv, cv._to_px(0.03, 0.5), cv._to_px(0.03, 0.05))  # a point at red, pulled down
    pts = clip.get("curve_hue_sat")
    assert len(pts) == 2 and pts[0][1] < 0.1
    assert not win.project.track("v1").clips[0].get("curve_hue_sat")            # only the current clip
    settle(win)
    after = mlt_px(win, 130)
    assert chroma(after) < 60, (base, after)
    win.undo()
    settle(win)
    assert len(win.project.track("v1").clips[1].get("curve_hue_sat")) == 1
    page.set_curve_mode("custom")
    assert cv.channel == "Y" and all(b.isVisible() for b in page.curve_keys.values())


@pytest.mark.parametrize("mode", ["HH", "HL", "LS", "SS", "SL"])
def test_every_flat_mode_draws(win, mode):  # noqa: F811
    win.acts["page_color"].trigger()
    win.color.set_curve_mode(mode)
    img = win.color.curves.grab().toImage()
    assert not img.isNull() and win.color.curves.flat()
    QTest.mouseClick(win.color.curves, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(0, 0))
