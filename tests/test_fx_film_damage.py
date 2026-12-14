"""Resolve's Film Damage (0.216.0) on a flat grey picture: Scratches draw bright upright lines that jump to a new place
every few frames and are the same each time a frame is shown again; Dust adds dark specks; Age tints the grey warm
(red over green over blue); with everything at 0 nothing changes."""
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, fx
from pr7ve.project import Project

W, H = 320, 180
GREY = 150


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def grey(qapp, tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(GREY, GREY, GREY))
    path = str(tmp_path / "grey.png")
    img.save(path)
    return path


def timeline(eng, path, **values):
    p = Project(W, H)
    m = p.add_media(path, build.probe(eng, path))
    c = p.place(getattr(m, "id", m), "v1", None, 0, 0, 50)[0]
    if values:
        fx.change(p, c.id, fx.add(p, c.id, "film_damage"), **values)
    return build.Timeline(eng, p)


def scratch_columns(pic):
    """Columns bright from top to bottom (sampled rows)."""
    return [x for x in range(W) if all(pic.pixel(x, y)[0] > GREY + 40 for y in range(10, H - 10, 20))]


def test_scratches_move_and_repeat(eng, grey):
    tl = timeline(eng, grey, scratches=100.0, dust=0.0, age=0.0, softness=0.0)
    seen = {}
    for f in range(0, 40, 3):
        seen[f] = scratch_columns(tl.producer.picture(f))
    assert sum(1 for cols in seen.values() if cols) >= 8           # most frames carry a scratch
    places = {tuple(cols) for cols in seen.values() if cols}
    assert len(places) >= 4                                         # and it moves
    for f in (3, 21):                                               # shown again: the same place
        assert scratch_columns(tl.producer.picture(f)) == seen[f]
    pic = tl.producer.picture(next(f for f, c in seen.items() if c))
    x = scratch_columns(pic)[0]
    assert abs(pic.pixel(min(W - 1, x + 12), 90)[0] - GREY) <= 4     # the picture beside it is untouched


def test_dust_specks(eng, grey):
    tl = timeline(eng, grey, scratches=0.0, dust=100.0, age=0.0, softness=0.0)
    pic = tl.producer.picture(5)
    dark = sum(1 for x in range(0, W, 2) for y in range(0, H, 2) if pic.pixel(x, y)[0] < GREY - 60)
    assert dark > 20
    assert not scratch_columns(pic)
    assert sum(1 for x in range(0, W, 2) for y in range(0, H, 2) if abs(pic.pixel(x, y)[0] - GREY) <= 4) > 0.9 * W * H / 4


def test_age_warms_the_grey(eng, grey):
    r, g, b = timeline(eng, grey, scratches=0.0, dust=0.0, age=100.0, softness=0.0).producer.picture(5).pixel(160, 90)[:3]
    assert r > g + 8 and g > b + 8


def test_nothing_at_zero(eng, grey):
    pic = timeline(eng, grey, scratches=0.0, dust=0.0, age=0.0, softness=0.0).producer.picture(5)
    assert all(abs(c - GREY) <= 3 for c in pic.pixel(160, 90)[:3])
