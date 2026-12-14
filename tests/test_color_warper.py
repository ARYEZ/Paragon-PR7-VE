"""Resolve's Color Warper (0.181.0, Hue - Saturation): a polar mesh over the colour wheel. A moved point turns /
(de)saturates the colours around it and fades out over the neighbouring cells; greys and far colours stay exact.
Checked in numbers, on MLT's real frames (it's in the LUT), through the WARPER tab's mesh (a real drag), saved
and reloaded, and Undo."""
import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from pr7ve import build, grade
from pr7ve.project import Project
from test_color import settle, win  # noqa: F401  (the window fixture: bands 0..99, red 100..159)


def rgb(*c):
    return np.array([c], np.float32)


def test_points_are_tidied():
    pts = grade.warp_points([(13, 4, 0.9, 0.0), (2, 0, 0.1, 0.1), (3, 2, 0.0, 0.0), (5, 3, 0.1, -2), (5, 3, 0.2, 0.1)])
    assert pts == ((1, 4, 0.5, 0.0), (5, 3, 0.2, 0.1))       # wrapped, clamped, centre / unmoved dropped, last wins
    assert grade.neutral({"warper": [(3, 2, 0.0, 0.0)]}) and not grade.neutral({"warper": pts})


def test_maths():
    g = grade.normal({"warper": [(0, 4, 1 / 3, 0.0)]})       # red's outer point turned a third: to green
    out = grade.run(g, rgb(1, 0, 0))[0]
    assert out[1] > 0.25 and out[0] < 0.02 and out[2] < 0.02
    assert abs(float((out * grade.LUMA).sum()) - 0.2126) < 0.01        # brightness kept
    assert np.array_equal(grade.run(g, rgb(0.5, 0.5, 0.5)), rgb(0.5, 0.5, 0.5))   # grey: no colour to move
    assert np.allclose(grade.run(g, rgb(0, 0, 1)), rgb(0, 0, 1))                   # blue: far from the point
    half = grade.warp_at(g["warper"], np.array([0.5 / 12]), np.array([1.0]))[0]    # half way to the next spoke
    assert abs(half[0] - 1 / 6) < 1e-4                                             # half the turn
    pale = grade.warp_at(g["warper"], np.array([0.0]), np.array([0.875]))[0]       # between rings 3 and 4
    assert abs(pale[0] - 1 / 6) < 1e-4
    less = grade.normal({"warper": [(0, 4, 0.0, -1.0)]})
    assert np.ptp(grade.run(less, rgb(1, 0, 0))[0]) < 0.02                         # all its saturation taken


def test_on_real_frames(eng, media):
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    (v,) = p.place("m1", "v1", None, 0, 0, 24)
    before = build.Timeline(eng, p).producer.picture(5, 320, 180).pixel(160, 90)[:3]
    assert before[0] > 150 and before[1] < 80
    p.set_props([v.id], warper=((0, 4, 1 / 3, 0.0), (0, 3, 1 / 3, 0.0)))
    after = build.Timeline(eng, p).producer.picture(5, 320, 180).pixel(160, 90)[:3]
    assert after[1] > after[0] + 60 and after[1] > after[2] + 60, after              # green now


def test_the_warper_tab(win, tmp_path):  # noqa: F811
    win.seek(130)                                             # the red clip
    win.acts["page_color"].trigger()
    page = win.color
    page.show_wheels("warper")
    mesh = page.warper
    assert mesh.isVisible() and page.wheel_heading.text() == "COLOR WARPER · HUE - SAT"
    start = mesh.where(0, 4)
    assert mesh.at(start) == (0, 4)
    to = mesh.where(4, 4, moved=False)                        # drag red's outer point a third of the way round
    QTest.mousePress(mesh, Qt.MouseButton.LeftButton, pos=start.toPoint())
    QTest.mouseMove(mesh, to.toPoint())
    QTest.mouseRelease(mesh, Qt.MouseButton.LeftButton, pos=to.toPoint())
    settle(win)
    clip = win.project.track("v1").clips[1]
    (h, r, dh, ds), = grade.warp_points(clip.get("warper"))
    assert (h, r) == (0, 4) and abs(dh - 1 / 3) < 0.02 and abs(ds) < 0.03
    assert page.wheel_tabs["warper"].text() == "WARPER •"
    path = tmp_path / "warped.pr7ve"
    win.project.save(path)
    assert grade.warp_points(Project.load(path).track("v1").clips[1].get("warper")) == ((h, r, dh, ds),)
    win.undo()                                                # the drag is one Undo step
    settle(win)
    assert not grade.warp_points(win.project.track("v1").clips[1].get("warper"))
    assert page.wheel_tabs["warper"].text() == "WARPER"
    win.redo()
    settle(win)
    QTest.mouseDClick(mesh, Qt.MouseButton.LeftButton, pos=mesh.where(0, 4).toPoint())   # double-click: back
    settle(win)
    assert not grade.warp_points(win.project.track("v1").clips[1].get("warper"))
