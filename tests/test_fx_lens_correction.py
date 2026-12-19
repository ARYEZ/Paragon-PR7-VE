"""Lens Correction (0.356.0), Resolve's Inspector Distortion: a wide lens bows straight lines outwards (barrel), a long
one inwards (pincushion); FFmpeg's lenscorrection bends them back. Real renders of a picture of straight lines that was
given exactly a barrel lens's fault."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
BARREL = 0.3                  # the fault: each pixel shows the scene at r (1 + 0.3 r^2), r in half-diagonals
COLUMNS = (24, 296)           # straight white lines in the scene, near the sides, where a lens bends them most


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def scene(x):
    """The straight scene: white columns on dark grey."""
    return np.where(np.min([np.abs(x - c) for c in COLUMNS], axis=0) < 2.5, 230, 30)


def save(tmp_path, k1: float):
    """The scene seen through a lens of fault k1 (0 = straight)."""
    y, x = np.mgrid[0:H, 0:W] + 0.5
    cx, cy = W / 2, H / 2
    r2 = ((x - cx) ** 2 + (y - cy) ** 2) / ((W * W + H * H) / 4)
    grey = scene(cx + (x - cx) * (1 + k1 * r2)).astype(np.uint8)
    img = QImage(W, H, QImage.Format.Format_RGB32)
    for yy in range(H):
        for xx in range(W):
            g = int(grey[yy, xx])
            img.setPixelColor(xx, yy, QColor(g, g, g))
    path = tmp_path / f"lens{k1:g}.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("lens_correction"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., 0].astype(float)


def centre(img, row):
    """The left line's middle on a row (its bright pixels' mean column), None when the row has none."""
    xs = np.nonzero(img[row, :W // 2] > 128)[0]
    return float(xs.mean()) if len(xs) else None


def bow(img):
    """How far the left line strays across the rows, in pixels: the middles' highest minus lowest."""
    xs = [x for x in (centre(img, row) for row in range(10, H - 10)) if x is not None]
    assert len(xs) > 100                                   # the line is there on nearly every row
    return max(xs) - min(xs)


def test_positive_distortion_straightens_a_barrel_lens(eng, tmp_path):
    path = save(tmp_path, BARREL)
    before = bow(render(eng, path))
    assert before >= 4                                     # the fault shows: the line is bowed
    bows = {d: bow(render(eng, path, distortion=float(d))) for d in range(10, 61, 10)}
    best = min(bows, key=bows.get)
    assert bows[best] <= 1.5                               # one setting puts it back straight (rounding aside)
    assert 10 < best < 60                                  # ... part of the way along, not at an end
    assert bows[60] >= before                              # overdone, it bows the other way


def test_negative_distortion_bends_straight_lines_inwards(eng, tmp_path):
    path = save(tmp_path, 0.0)
    assert bow(render(eng, path)) <= 1.5
    img = render(eng, path, distortion=-60.0)
    assert bow(img) >= 4
    assert centre(img, H // 2) < centre(img, 26)           # the middle pushed further out than the ends (a
                                                           # pincushion's inward bow undone)


def test_settings_reach_ffmpeg():
    assert fx.lens_correction(fx.new("lens_correction")) == []            # off at the defaults: no filter
    e = {**fx.new("lens_correction"), "distortion": 40.0, "edges": -50.0, "x": 10.0, "y": 20.0}
    (service, props), = fx.lens_correction(e)
    assert service == "avfilter.lenscorrection"
    assert float(props["av.k1"]) == pytest.approx(-0.4 * fx.LENS_K1)
    assert float(props["av.k2"]) == pytest.approx(0.5 * fx.LENS_K2)
    assert float(props["av.cx"]) == pytest.approx(0.6) and float(props["av.cy"]) == pytest.approx(0.3)   # Y up
    assert "lens_correction" in fx.EFFECTS and not fx.is_audio("lens_correction")
