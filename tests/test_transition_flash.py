"""Resolve's Brightness Flash transition (0.311.0, build.py out_filters / in_filters): A brightens and burns out to
white by the cut, B comes out of the white and settles to itself; before and after, each shot is as it was."""
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, effects, transitions
from pr7ve.project import Project

RED, DARK = (200, 30, 50), (30, 26, 28)


@pytest.fixture
def proj(eng, tmp_path):
    p = Project(320, 180)
    for name, c in (("red", RED), ("dark", DARK)):
        img = QImage(320, 180, QImage.Format.Format_RGB32)
        img.fill(QColor(*c))
        assert img.save(str(tmp_path / f"{name}.png"))
        p.add_media(str(tmp_path / f"{name}.png"), build.probe(eng, str(tmp_path / f"{name}.png")))
    p.place("m1", "v1", None, 0, 0, 59)
    p.place("m2", "v1", None, 40, 0, 79)
    p.set_transition(p.track("v1").clips[1].id, 20, kind="flash")      # frames 30..49 around the cut at 40
    return p


def px(eng, p, n):
    tl = build.Timeline(eng, p)
    try:
        return tl.producer.picture(n).pixel(160, 90)[:3]
    finally:
        tl.close()


def near(a, b, tol=12):
    return max(abs(x - y) for x, y in zip(a, b)) <= tol


def test_the_cut_is_white(eng, proj):
    assert min(px(eng, proj, 40)) >= 245
    assert min(px(eng, proj, 39)) >= 235 and min(px(eng, proj, 41)) >= 235


def test_each_side_brightens_towards_the_cut(eng, proj):
    a = [sum(px(eng, proj, n)) for n in (30, 34, 38)]
    b = [sum(px(eng, proj, n)) for n in (42, 46, 49)]
    assert a[0] < a[1] < a[2] and b[0] > b[1] > b[2]


def test_outside_the_transition_nothing_changes(eng, proj):
    assert near(px(eng, proj, 29), RED)
    assert near(px(eng, proj, 50), DARK)


def test_listed():
    assert transitions.KINDS["flash"] == "Brightness Flash" and "flash" in effects.TRANSITION_KINDS
    assert "flash" in transitions.NO_ANGLE
