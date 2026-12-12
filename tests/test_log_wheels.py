"""Resolve's Log wheels (Shadow / Midtone / Highlight, LOW / HIGH RANGE): the grade maths, the LUT MLT plays, and the
COLOR page's LOG tab driven with the mouse. Renders are read back from MLT."""
import numpy as np
from conftest import close_to
from PySide6.QtCore import QPointF

from pr7ve import build, grade
from pr7ve.project import GRADE, Project
from test_color import drag, mlt_px, settle, win  # noqa: F401  (the window fixture)


def run(g, *colours):
    out = grade.run(dict(GRADE, **g), np.array(colours, np.float32) / 255.0)
    return [tuple(int(round(x * 255)) for x in c) for c in out]


DARK, MID, BRIGHT = (20, 20, 20), (115, 115, 115), (230, 230, 230)


def test_the_weights_split_the_tones_and_add_up_to_one():
    y = np.linspace(0, 1, 101)
    s, m, h = grade.log_weights(y, 0.333, 0.55)
    assert np.allclose(s + m + h, 1)
    assert s[0] == 1 and h[100] == 1 and m[44] > 0.9                # black, white, between the ranges
    assert s[60] == 0 and h[20] == 0                                # each stays in its own tones
    s2, _m, _h = grade.log_weights(y, 0.6, 0.8)                      # a higher LOW RANGE widens the shadows
    assert s2[45] > s[45]


def test_each_wheel_moves_only_its_tones():
    assert grade.neutral(GRADE)
    assert not grade.neutral(dict(GRADE, log_shadow=(0.1, 0.0, 0.0)))
    d, m, b = run({"log_shadow": (0.1, 0.0, 0.0)}, DARK, MID, BRIGHT)
    assert d[0] > DARK[0] + 20 and m == MID and b == BRIGHT
    d, m, b = run({"log_midtone": (0.0, 0.0, 0.1)}, DARK, MID, BRIGHT)
    assert d == DARK and m[2] > MID[2] + 20 and b == BRIGHT
    d, m, b = run({"log_highlight": (-0.1, -0.1, -0.1)}, DARK, MID, BRIGHT)
    assert d == DARK and m == MID and b[0] < BRIGHT[0] - 20
    # moving HIGH RANGE up takes a light grey out of the highlights
    (lit,) = run({"log_highlight": (0.1, 0.1, 0.1), "log_high": 0.55}, (170, 170, 170))
    (kept,) = run({"log_highlight": (0.1, 0.1, 0.1), "log_high": 0.85}, (170, 170, 170))
    assert lit[0] > 190 and kept == (170, 170, 170)


def test_saved_triples_come_back_as_tuples():
    p = Project(320, 180)
    p2 = Project.from_dict(p.to_dict())
    assert p2.to_dict() == p.to_dict()
    g = grade.normal({"log_shadow": [0.1, 0, 0]})
    assert g["log_shadow"] == (0.1, 0.0, 0.0) and g["log_low"] == 0.333


def test_mlt_plays_the_log_wheels(eng, media):
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    c, _ = p.place("m1", "v1", "a1", 0, 0, 59)
    g = {"log_shadow": (0.0, 0.0, 0.15), "log_highlight": (-0.15, -0.15, -0.15)}
    p.set_props([c.id], **g)
    tl = build.Timeline(eng, p)
    assert not tl.problems
    plain = build.Timeline(eng, p, ungraded={c.id}).producer.picture(5)
    got = tl.producer.picture(5)
    for x in range(10, 320, 30):                                     # every band: MLT's colour is grade.run's
        src = plain.pixel(x, 90)[:3]
        (want,) = run(g, src)
        assert close_to(got.pixel(x, 90)[:3], want, 6), (x, src, got.pixel(x, 90)[:3], want)
    data = p.to_dict()
    assert Project.from_dict(data).to_dict() == data


def test_the_log_tab_on_the_color_page(win):  # noqa: F811
    win.seek(130)                                                    # red.mp4: its luma is in the shadows
    win.acts["page_color"].trigger()
    page = win.color
    assert page.wheel_pages.currentIndex() == 0
    page.show_wheels("log")
    assert page.wheel_pages.currentIndex() == 1 and page.wheel_tabs["log"].isChecked()
    w = page.wheels["log_shadow"]
    assert w.isVisible() and not page.wheels["lift"].isVisible()
    base = mlt_px(win, 130)
    d = w.disc()
    drag(w, d.center(), QPointF(d.center().x(), d.top() + 4))        # the dot pulled up the disc
    clip = win.project.track("v1").clips[1]
    assert clip.get("log_shadow") and any(abs(x) > 0.05 for x in clip.get("log_shadow"))
    assert win.project.track("v1").clips[0].get("log_shadow") == (0.0, 0.0, 0.0)   # only the current clip
    settle(win)
    assert mlt_px(win, 130) != base
    s = page.scrubs["log_high"]
    assert s.isVisible()
    page.set_value("log_high", 0.7)
    assert clip.get("log_high") == 0.7
    win.undo()
    settle(win)
    assert win.project.track("v1").clips[1].get("log_high") == 0.55
    page.show_wheels("primaries")
    assert page.wheels["lift"].isVisible()
