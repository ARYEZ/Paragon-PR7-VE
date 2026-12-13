"""Resolve's Blur palette (RADIUS: 0.50 untouched, higher blurs, lower sharpens), per node and inside its window. The
render is MLT's gblur / unsharp; the COLOR preview is numpy's version of the same."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, grade, nodes
from pr7ve.project import GRADE, Project
from test_color import settle, win  # noqa: F401  (the window fixture)

PEARL, RED = (235, 230, 225), (200, 20, 40)


@pytest.fixture
def stripes(tmp_path):
    """Vertical stripes 20 pixels wide, pearl and red: hard edges every 20 pixels."""
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    for x in range(320):
        c = QColor(*(PEARL if (x // 20) % 2 else RED))
        for y in range(180):
            img.setPixelColor(x, y, c)
    path = tmp_path / "stripes.png"
    assert img.save(str(path))
    return str(path)


def row(img, y=90):
    return np.array([img.pixel(x, y)[:3] for x in range(img.width)], np.float32)


def steepest(px, a=0, b=None):
    """The biggest step between neighbouring pixels: a hard edge is one big step, a blurred one many small ones."""
    return float(np.abs(np.diff(px[a:b], axis=0)).max())


def detail(px, a=0, b=None):
    """How much the picture changes from pixel to pixel along a row (edges make it big, a blur makes it small)."""
    return float(np.abs(np.diff(px[a:b], axis=0)).sum())


def stripes_project(eng, path, **props):
    p = Project(320, 180)
    m = p.add_media(path, build.probe(eng, path))
    c = p.place(m.id, "v1", None, 0, 0, 9)[0]
    if props:
        p.set_props([c.id], **props)
    return p, c


def test_radius_maths():
    assert GRADE["blur_radius"] == 0.5 and grade.spatial(GRADE) == (0.0, 0.0)
    sigma, amount = grade.spatial({"blur_radius": 1.0})
    assert sigma == grade.BLUR_MAX and amount == 0
    sigma, amount = grade.spatial({"blur_radius": 0.0})
    assert sigma == 0 and amount == grade.SHARPEN_MAX
    assert not grade.neutral({"blur_radius": 0.8})                  # a blur counts as a grade ...
    assert grade.lut_file({"blur_radius": 0.8}) is None              # ... but makes no LUT
    assert grade.key({"blur_radius": 0.8, "saturation": 0.5}) == grade.key({"saturation": 0.5})


def test_mlt_blurs_and_sharpens(eng, stripes):
    p, c = stripes_project(eng, stripes)
    plain = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    p.set_props([c.id], blur_radius=0.9)
    soft = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    p.set_props([c.id], blur_radius=0.1)
    crisp = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    assert np.abs(np.diff(soft, axis=0)).max() < np.abs(np.diff(plain, axis=0)).max() * 0.6   # edges spread out
    assert detail(crisp) > detail(plain) * 1.1                       # overshoot at every edge
    assert abs(soft.mean() - plain.mean()) < 4                       # no colour change, only sharpness


def test_the_preview_matches_the_render(eng, stripes):
    p, c = stripes_project(eng, stripes, blur_radius=0.9)
    plain = build.Timeline(eng, p, ungraded={c.id}).producer.picture(5, 320, 180)
    got = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    a = np.array([[plain.pixel(x, y)[:3] for x in range(320)] for y in range(180)], np.uint8)
    want = nodes.preview(a, c)[90].astype(np.float32)
    assert np.abs(got - want).mean() < 6, np.abs(got - want).mean()


def test_a_window_limits_the_blur(eng, stripes):
    p, c = stripes_project(eng, stripes)
    plain = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    left = {"shape": "circle", "x": 0.25, "y": 0.5, "w": 0.45, "h": 0.9, "angle": 0.0, "soft": 0.0, "invert": False}
    p.set_props([c.id], blur_radius=1.0, **nodes.set_window(c, 0, nodes.window_of(left)))
    got = row(build.Timeline(eng, p).producer.picture(5, 320, 180))
    assert steepest(got, 50, 110) < steepest(plain, 50, 110) * 0.6   # blurred inside the circle
    assert np.abs(got[200:310] - plain[200:310]).max() <= 3          # untouched outside


def test_the_blur_tab(win):  # noqa: F811
    win.seek(5)
    win.acts["page_color"].trigger()
    page = win.color
    page.show_wheels("blur")
    s = page.scrubs["blur_radius"]
    assert s.isVisible() and s.fmt(s.value) == "0.50"
    win._knob_begin()
    page.set_value("blur_radius", 0.9)
    clip = win.project.track("v1").clips[0]
    assert clip.get("blur_radius") == 0.9
    settle(win)
    (sigma_filter,) = win.timeline.spatial_filters(grade.of(clip))   # the viewer's build blurs it
    assert sigma_filter is not None
    win.undo()
    settle(win)
    assert win.project.track("v1").clips[0].get("blur_radius") == 0.5
    assert page.scrubs["blur_radius"].value == 0.5
