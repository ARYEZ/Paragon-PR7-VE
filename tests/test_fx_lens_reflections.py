"""Resolve FX Lens Reflections (0.226.0): ghosts of the brightest light, mirrored through the frame's middle, appear
on the far side: a white dot at the top left lights spots towards the bottom right, the dark elsewhere stays dark, a
Threshold above the light gives no ghosts, and Brightness 0 leaves the clip alone. Read from real renders."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, effects, fx
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def light(qapp, tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(20, 20, 20))
    q = QPainter(img)
    q.setBrush(QColor(235, 235, 235))
    q.setPen(QColor(235, 235, 235))
    q.drawEllipse(52, 32, 16, 16)                              # a light round (60, 40), below Threshold 100's level
    q.end()
    path = tmp_path / "light.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("lens_reflections"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float).mean(axis=2)


def ghost_at(s):
    """Where the ghost of the light at (60, 40) lands for a ghost scale s: mirrored through (160, 90), times s."""
    return round(160 + s * 100), round(90 + s * 50)


def test_ghosts_on_the_far_side(eng, light):
    plain = render(eng, light)
    lit = render(eng, light, threshold=70.0, brightness=150.0, softness=20.0)
    for s in fx.REFLECT_GHOSTS:
        x, y = ghost_at(s)
        if x < W and y < H:
            assert lit[y, x] > plain[y, x] + 25, (s, lit[y, x], plain[y, x])
    assert abs(lit[150, 40] - plain[150, 40]) <= 3            # the dark bottom left: no ghost there
    assert lit[40, 60] >= plain[40, 60] - 3                   # the light itself: only ever lighter


def test_threshold_and_brightness(eng, light):
    plain = render(eng, light)
    x, y = ghost_at(fx.REFLECT_GHOSTS[1])
    assert abs(render(eng, light, threshold=100.0, brightness=150.0)[y, x] - plain[y, x]) <= 3
    clip = type("C", (), {"props": {"fx": [dict(fx.new("lens_reflections"), brightness=0.0)]}})()
    assert fx.filters(clip) == []


def test_listed_with_the_effects():
    assert "fx.lens_reflections" in effects.TABS["EFFECTS"]
