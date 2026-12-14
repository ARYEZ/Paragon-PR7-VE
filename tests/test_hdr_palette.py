"""Resolve's HDR palette: exposure / saturation per brightness zone (raised-cosine weights that add up to 1), in the
LUT; checked in numbers, on real frames and through the COLOR page's HDR tab."""

import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, grade
from pr7ve.project import GRADE, Project
from test_color import settle, win  # noqa: F401  (the window fixture)

DARK, LIGHT = (60, 60, 60), (230, 230, 230)


@pytest.fixture
def patches(tmp_path):
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    for x in range(320):
        c = QColor(*(DARK if x < 160 else LIGHT))
        for y in range(180):
            img.setPixelColor(x, y, c)
    path = tmp_path / "greys.png"
    img.save(str(path))
    return path


def test_weights_add_up():
    y = np.linspace(0, 1, 501, dtype=np.float32)
    assert np.allclose(grade.hdr_weights(y).sum(-1), 1, atol=1e-5)


def test_maths():
    px = np.array([[[0.4, 0.4, 0.4], [0.9, 0.9, 0.9], [0.5, 0.3, 0.2]]], np.float32)
    assert np.allclose(grade.run(dict(GRADE), px), px, atol=1e-4)
    assert grade.neutral(dict(GRADE))
    out = grade.run(dict(GRADE, hdr_shadow_exp=1.0), px)[0]
    assert out[0, 0] > 0.6                                           # a dark grey brighter
    assert abs(out[1, 0] - 0.9) < 0.02                               # a highlight as it was
    flat = grade.run(dict(GRADE, hdr_global_sat=-1.0), px)[0]
    assert np.ptp(flat[2]) < 0.01                                    # saturation off = grey
    assert not grade.neutral(dict(GRADE, hdr_light_sat=0.2))


def test_on_real_frames(eng, patches):
    p = Project(320, 180)
    m = p.add_media(patches, build.probe(eng, patches))
    (v,) = p.place(m.id, "v1", "a1", 0, 0, 24)

    def read():
        pic = build.Timeline(eng, p).producer.picture(5, 320, 180)
        return [np.array(pic.pixel(x, 90)[:3], float).mean() for x in (80, 240)]

    before = read()
    p.set_props([v.id], hdr_dark_exp=1.0)
    after = read()
    assert after[0] > before[0] + 25                                 # the dark half lifted
    assert abs(after[1] - before[1]) <= 6                            # the light half nearly as it was


def test_the_hdr_tab(win):  # noqa: F811
    win.seek(5)
    win.acts["page_color"].trigger()
    page = win.color
    page.show_wheels("hdr")
    page.show_hdr(2)                                                 # DARK
    assert page.scrubs["hdr_dark_exp"].isVisible() and page.wheel_heading.text() == "HDR · ZONES"
    win._knob_begin()
    page.set_value("hdr_dark_exp", 0.5)
    assert win.project.track("v1").clips[0].get("hdr_dark_exp") == 0.5
    settle(win)
    assert page.hdr_keys["dark"].text() == "DARK •" and page.hdr_keys["black"].text() == "BLACK"
    win.undo()
    settle(win)
    assert win.project.track("v1").clips[0].get("hdr_dark_exp") == 0.0
    assert page.hdr_keys["dark"].text() == "DARK"
