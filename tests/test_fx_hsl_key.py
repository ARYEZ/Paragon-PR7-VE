"""Resolve FX HSL Keyer (0.239.0): colours inside a hue / saturation / luminance range are keyed out (the track below
shows there), the rest stays; Invert keeps only them; a grey of any hue angle stays (below Saturation low); the
luminance limits leave out a too-dark shade of the hue. Real renders over a pearl track."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
RED, GREEN, DARK_GREEN, GREY, PEARL = (200, 30, 50), (40, 200, 60), (6, 30, 9), (128, 128, 128), (246, 238, 234)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def picture(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*RED))
    q = QPainter(img)
    q.fillRect(20, 40, 80, 100, QColor(*GREEN))
    q.fillRect(120, 40, 80, 100, QColor(*DARK_GREEN))
    q.fillRect(220, 40, 80, 100, QColor(*GREY))
    q.end()
    path = tmp_path / "card.png"
    assert img.save(str(path))
    under = QImage(W, H, QImage.Format.Format_RGB32)
    under.fill(QColor(*PEARL))
    assert under.save(str(tmp_path / "under.png"))
    return path, tmp_path / "under.png"


def render(eng, tmp_path, **params):
    top, under = picture(tmp_path)
    p = Project(W, H)
    v2 = p.add_track("video").id
    m = p.add_media(str(under), build.probe(eng, str(under)))
    p.place(m.id, "v1", None, 0, 0, 24)
    m = p.add_media(str(top), build.probe(eng, str(top)))
    c = p.place(m.id, v2, None, 0, 0, 24)[0]
    if params is not None:
        c.props["fx"] = [{**fx.new("hsl_key"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    img = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)
    return {k: img[90, x] for k, x in (("green", 60), ("dark", 160), ("grey", 260), ("red", 310))}


def near(px, colour, tol=16):
    return np.abs(px - np.array(colour)).max() <= tol


def test_green_is_keyed_out(eng, tmp_path):
    out = render(eng, tmp_path, hue=125.0, width=60.0, sat_low=25.0, lum_low=10.0, lum_high=95.0, softness=5.0)
    assert near(out["green"], PEARL)                 # keyed: the track below
    assert near(out["dark"], DARK_GREEN)             # below Luminance low
    assert near(out["grey"], GREY) and near(out["red"], RED)


def test_invert_keeps_only_the_range(eng, tmp_path):
    out = render(eng, tmp_path, hue=125.0, width=60.0, sat_low=25.0, lum_low=10.0, lum_high=95.0, softness=5.0,
                 invert=1.0)
    assert near(out["green"], GREEN)
    assert near(out["dark"], PEARL) and near(out["grey"], PEARL) and near(out["red"], PEARL)


def test_red_hue_and_the_wrap(eng, tmp_path):
    # red sits near 350 degrees: a band round 0 reaches it across the wrap
    out = render(eng, tmp_path, hue=5.0, width=60.0, sat_low=25.0, lum_low=5.0, lum_high=95.0, softness=5.0)
    assert near(out["red"], PEARL) and near(out["green"], GREEN) and near(out["grey"], GREY)


def test_tile():
    assert effects.preview("fx.hsl_key") is not None
