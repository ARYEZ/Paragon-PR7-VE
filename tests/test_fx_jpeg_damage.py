"""Resolve FX JPEG Damage (0.232.0): at a low quality every block on the frame's grid flattens and the levels band
into coarse steps; Quality 100 leaves the picture alone; Block size sets the squares. Read from real renders."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def smooth(qapp, tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    q = QPainter(img)
    g = QLinearGradient(0, 0, W, H)
    g.setColorAt(0, QColor(20, 10, 15))
    g.setColorAt(1, QColor(240, 120, 60))
    q.fillRect(0, 0, W, H, g)
    q.end()
    path = tmp_path / "smooth.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("jpeg_damage"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def block_spread(a, n):
    """The mean range of levels inside each n x n block of the frame's grid (0 = every block flat)."""
    g = a.mean(axis=2)
    spreads = [np.ptp(g[y:y + n, x:x + n]) for y in range(0, H - n + 1, n) for x in range(0, W - n + 1, n)]
    return float(np.mean(spreads))


def test_quality_100_changes_nothing(eng, smooth):
    plain = render(eng, smooth)
    clean = render(eng, smooth, quality=100.0)
    assert fx.jpeg_damage({**fx.new("jpeg_damage"), "quality": 100.0}, 1.0) == []
    assert np.abs(clean - plain).max() <= 1


def test_low_quality_flattens_blocks_and_bands_the_levels(eng, smooth):
    plain = render(eng, smooth)
    bad = render(eng, smooth, quality=0.0, block=8.0)
    assert block_spread(plain, 8) > 2.5
    assert block_spread(bad, 8) < 1.5                          # each 8 x 8 square is one level
    assert len(np.unique(bad[90, :, 0])) < len(np.unique(plain[90, :, 0])) / 4      # banded
    row = bad[90].mean(axis=1)
    jumps = [x for x in range(1, W) if abs(row[x] - row[x - 1]) > 0.5]
    assert jumps and all(x % 8 == 0 for x in jumps)            # steps only on the block grid
    assert abs(bad.mean() - plain.mean()) < 8                  # the picture's brightness kept


def test_block_size_sets_the_squares(eng, smooth):
    bad = render(eng, smooth, quality=0.0, block=16.0)
    assert block_spread(bad, 16) < 1.5
    row = bad[90].mean(axis=1)
    jumps = [x for x in range(1, W) if abs(row[x] - row[x - 1]) > 0.5]
    assert jumps and all(x % 16 == 0 for x in jumps)


def test_some_damage_is_in_between(eng, smooth):
    plain = render(eng, smooth)
    some = render(eng, smooth, quality=60.0, block=8.0)
    bad = render(eng, smooth, quality=0.0, block=8.0)
    off = lambda a: float(np.abs(a - plain).mean())
    assert 0.5 < off(some) < off(bad)                          # changed, but less than at Quality 0


def test_the_tile_draws(qapp):
    assert not effects.preview("fx.jpeg_damage").isNull()
