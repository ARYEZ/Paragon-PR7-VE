"""Resolve FX Watercolor (0.231.0): fine texture washed out while a hard colour edge stays, blacks lifted towards
white, and a paper grain that's the same on every frame. Read from real renders."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
EDGE_X = 160


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def shot(qapp, tmp_path):
    """Left half: a speckled warm texture (4 px blocks); right half: flat dark blue-free onyx; a hard edge between."""
    img = QImage(W, H, QImage.Format.Format_RGB32)
    q = QPainter(img)
    rng = np.random.default_rng(1)
    for y in range(0, H, 4):
        for x in range(0, EDGE_X, 4):
            v = int(rng.integers(60, 200))
            q.fillRect(x, y, 4, 4, QColor(v, v // 2, 40))
    q.fillRect(EDGE_X, 0, W - EDGE_X, H, QColor(20, 14, 16))
    q.end()
    path = tmp_path / "shot.png"
    assert img.save(str(path))
    return path


def render(eng, path, at=5, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params is not None:
        c.props["fx"] = [{**fx.new("watercolor"), **params}]
    pic = build.Timeline(eng, p).producer.picture(at, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def texture(a, x0, x1):
    return float(np.abs(np.diff(a[20:H - 20, x0:x1].mean(axis=2), axis=1)).mean())


def test_texture_is_washed_out_and_the_edge_stays(eng, shot):
    plain = render(eng, shot, brush=0.0, wash=0.0, pale=0.0, paper=0.0)
    painted = render(eng, shot, brush=5.0, wash=6.0, pale=0.0, paper=0.0)
    assert texture(painted, 10, EDGE_X - 10) < texture(plain, 10, EDGE_X - 10) * 0.5
    row = painted[90, EDGE_X - 6:EDGE_X + 6].mean(axis=1)
    assert row[:3].mean() > row[-3:].mean() + 35               # still a step from warm to dark
    assert row[4] > row[-3:].mean() + 25 and row[7] < row[-3:].mean() + 6     # within a few pixels: sharp
    assert abs(painted[90, EDGE_X - 3].mean() - painted[90, EDGE_X - 12].mean()) < 25   # no smear across it
    assert np.abs(painted[:, EDGE_X + 10:] - plain[:, EDGE_X + 10:]).max() <= 3          # a flat area is kept


def test_nothing_changes_at_zero(eng, shot):
    plain = render(eng, shot, brush=0.0, wash=0.0, pale=0.0, paper=0.0)
    assert fx.watercolor({**fx.new("watercolor"), "brush": 0.0, "wash": 0.0, "pale": 0.0, "paper": 0.0}, 1.0) == []
    base = Project(W, H)
    m = base.add_media(str(shot), build.probe(eng, str(shot)))
    base.place(m.id, "v1", None, 0, 0, 24)
    pic = build.Timeline(eng, base).producer.picture(5, W, H)
    none = np.frombuffer(pic.rgba, np.uint8).reshape(H, W, 4)[..., :3].astype(float)
    assert np.abs(plain - none).max() <= 1


def test_paleness_lifts_the_darks(eng, shot):
    plain = render(eng, shot, brush=0.0, wash=0.0, pale=0.0, paper=0.0)
    pale = render(eng, shot, brush=0.0, wash=0.0, pale=100.0, paper=0.0)
    dark, lifted = plain[90, 240].mean(), pale[90, 240].mean()
    assert dark < 25 and lifted > 120                          # half way to white from black
    assert pale[90, 240].max() - pale[90, 240].min() < 30      # still a near-grey, no tint added


def test_paper_grain_is_the_same_on_every_frame(eng, shot):
    plain = render(eng, shot, brush=0.0, wash=0.0, pale=0.0, paper=0.0)
    a = render(eng, shot, at=3, brush=0.0, wash=0.0, pale=0.0, paper=100.0)
    b = render(eng, shot, at=11, brush=0.0, wash=0.0, pale=0.0, paper=100.0)
    flat = (slice(20, H - 20), slice(EDGE_X + 10, W - 10))
    assert texture(a, EDGE_X + 10, W - 10) > texture(plain, EDGE_X + 10, W - 10) + 3   # grain on the flat area
    assert np.abs(a[flat] - b[flat]).max() <= 1                # the paper doesn't crawl


def test_the_tile_draws(qapp):
    assert not effects.preview("fx.watercolor").isNull()
