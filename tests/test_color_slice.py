"""Resolve's Color Slice: one colour range's HUE / SAT / DENSITY moves only that range (greys and other ranges stay),
checked on real frames of a picture with a skin, a blue and a grey patch, and through the COLOR page's SLICE tab."""

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, grade
from pr7ve.project import GRADE, Project
from test_color import settle, win  # noqa: F401  (the window fixture)

SKIN, BLUE, GREY = (205, 140, 105), (50, 90, 210), (128, 128, 128)


@pytest.fixture
def patches(tmp_path):
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    for x0, c in ((0, SKIN), (107, BLUE), (214, GREY)):
        for x in range(x0, min(320, x0 + 106)):
            for y in range(180):
                img.setPixelColor(x, y, QColor(*c))
    path = tmp_path / "patches.png"
    img.save(str(path))
    return path


def project(eng, path):
    p = Project(320, 180)
    m = p.add_media(path, build.probe(eng, path))
    (v,) = p.place(m.id, "v1", "a1", 0, 0, 24)
    return p, v


def colours(tl):
    pic = tl.producer.picture(5, 320, 180)
    return [np.array(pic.pixel(x, 90)[:3], float) for x in (53, 160, 267)]


def sat(c):
    return (c.max() - c.min()) / max(c.max(), 1)


def test_weights_share_out_the_hues():
    h = np.linspace(0, 1, 361, dtype=np.float32)
    w = grade.slice_weights(h)
    assert np.allclose(w.sum(-1), 1, atol=1e-5)                    # every hue fully shared out
    for k, (_n, centre) in enumerate(grade.SLICES):
        assert grade.slice_weights(np.array([centre / 360], np.float32))[0, k] == pytest.approx(1)


def test_maths_leaves_other_ranges_and_greys():
    px = np.array([[SKIN, BLUE, GREY]], np.float32) / 255
    g = dict(GRADE, slice_skin_sat=1.0, slice_skin_den=0.5)
    out = grade.run(g, px)[0]
    assert sat(out[0]) > sat(px[0, 0]) + 0.05                       # skin more saturated
    assert np.allclose(out[1:], px[0, 1:], atol=1e-4)               # blue and grey untouched
    turned = grade.run(dict(GRADE, slice_blue_hue=1.0), px)[0]
    h0, _s = grade.hsv_parts(px[0, 1:2])
    h1, _s = grade.hsv_parts(turned[1:2])
    assert (h1[0] - h0[0]) * 360 == pytest.approx(grade.SLICE_TURN * 360, abs=2)
    assert not grade.neutral(g) and grade.neutral(dict(GRADE))


def test_on_real_frames(eng, patches):
    p, v = project(eng, patches)
    before = colours(build.Timeline(eng, p))
    p.set_props([v.id], slice_skin_sat=-1.0, slice_blue_den=1.0)
    after = colours(build.Timeline(eng, p))
    assert sat(after[0]) < sat(before[0]) * 0.3                    # skin nearly grey
    assert after[1].mean() < before[1].mean() - 15                  # blue darker (density)
    assert np.abs(after[2] - before[2]).max() <= 2                  # grey as it was


def test_the_slice_tab(win):  # noqa: F811
    win.seek(5)
    win.acts["page_color"].trigger()
    page = win.color
    page.show_wheels("slice")
    page.show_slice(1)                                              # SKIN
    s = page.scrubs["slice_skin_sat"]
    assert s.isVisible() and page.wheel_heading.text() == "COLOR SLICE"
    win._knob_begin()
    page.set_value("slice_skin_sat", 0.4)
    clip = win.project.track("v1").clips[0]
    assert clip.get("slice_skin_sat") == 0.4
    settle(win)
    assert page.slice_keys["skin"].text() == "SKIN •" and page.slice_keys["red"].text() == "RED"
    win.undo()
    settle(win)
    assert win.project.track("v1").clips[0].get("slice_skin_sat") == 0.0
    assert page.scrubs["slice_skin_sat"].value == 0.0 and page.slice_keys["skin"].text() == "SKIN"
