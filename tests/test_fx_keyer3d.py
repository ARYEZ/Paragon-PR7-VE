"""Resolve FX 3D Keyer (0.308.0): colours near the key colour are keyed out (the track below shows there), a shadow
of the screen too (Luma weight), a different colour stays; Invert keeps only the near colours; Range 1 keys almost
nothing. Real renders over a pearl track."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
SCREEN, SHADOW, RED, GREY, PEARL = (40, 200, 60), (20, 110, 30), (200, 30, 50), (128, 128, 128), (246, 238, 234)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def render(eng, tmp_path, **params):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*RED))
    q = QPainter(img)
    q.fillRect(20, 40, 80, 100, QColor(*SCREEN))
    q.fillRect(120, 40, 80, 100, QColor(*SHADOW))
    q.fillRect(220, 40, 80, 100, QColor(*GREY))
    q.end()
    top = tmp_path / "card.png"
    assert img.save(str(top))
    under = QImage(W, H, QImage.Format.Format_RGB32)
    under.fill(QColor(*PEARL))
    assert under.save(str(tmp_path / "under.png"))
    p = Project(W, H)
    v2 = p.add_track("video").id
    m = p.add_media(str(tmp_path / "under.png"), build.probe(eng, str(tmp_path / "under.png")))
    p.place(m.id, "v1", None, 0, 0, 24)
    m = p.add_media(str(top), build.probe(eng, str(top)))
    c = p.place(m.id, v2, None, 0, 0, 24)[0]
    c.props["fx"] = [{**fx.new("keyer_3d"), "color": "#28C83C", **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    img = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)
    return {k: img[90, x] for k, x in (("screen", 60), ("shadow", 160), ("grey", 260), ("red", 310))}


def near(px, colour, tol=16):
    return np.abs(px - np.array(colour)).max() <= tol


def test_the_screen_and_its_shadow_are_keyed_out(eng, tmp_path):
    out = render(eng, tmp_path, range=40.0, softness=5.0, luma=20.0)
    assert near(out["screen"], PEARL)
    assert near(out["shadow"], PEARL)                # same colour differences, darker: near with a low luma weight
    assert near(out["grey"], GREY)
    assert near(out["red"], RED)


def test_a_full_luma_weight_keeps_the_shadow(eng, tmp_path):
    out = render(eng, tmp_path, range=20.0, softness=0.0, luma=100.0)
    assert near(out["screen"], PEARL)
    assert near(out["shadow"], SHADOW)


def test_invert_keeps_only_the_screen(eng, tmp_path):
    out = render(eng, tmp_path, range=40.0, softness=5.0, luma=20.0, invert=1.0)
    assert near(out["screen"], SCREEN)
    assert near(out["grey"], PEARL)
    assert near(out["red"], PEARL)


def test_the_distance_rule():
    e = {**fx.new("keyer_3d"), "color": "#28C83C", "luma": 100.0}
    assert fx.keyer_3d_distance(e, (40, 200, 60)) < 1e-6
    assert fx.keyer_3d_distance(e, (128, 128, 128)) > fx.keyer_3d_distance(e, (20, 110, 30))
    assert fx.keyer_3d_distance({**e, "luma": 0.0}, (20, 110, 30)) < fx.keyer_3d_distance(e, (20, 110, 30))
