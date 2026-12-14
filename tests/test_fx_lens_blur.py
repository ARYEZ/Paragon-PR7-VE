"""Resolve's Lens Blur (0.213.0): an edge softens over about the radius and no further, colours keep their hue, the
frame's own edges stay solid, Radius 0 changes nothing, and a small bright point spreads into a flat round disc."""
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx
from pr7ve.project import Project

W, H = 320, 180
ORANGE, DARK = (255, 128, 64), (32, 8, 16)


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def picture(qapp, tmp_path, name, draw):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*DARK))
    q = QPainter(img)
    draw(q)
    q.end()
    path = str(tmp_path / name)
    img.save(path)
    return path


def one(eng, path, **values):
    p = Project(W, H)
    m = p.add_media(path, build.probe(eng, path))
    c = p.place(getattr(m, "id", m), "v1", None, 0, 0, 24)[0]
    if values:
        i = fx.add(p, c.id, "lens_blur")
        fx.change(p, c.id, i, **values)
    return build.Timeline(eng, p).producer.picture(5)


def test_an_edge_softens_over_the_radius(qapp, tmp_path, eng):
    path = picture(qapp, tmp_path, "half.png", lambda q: q.fillRect(0, 0, W // 2, H, QColor(*ORANGE)))
    r = fx.LENS_REACH * H                       # Radius 100: about 11 px here
    pic = one(eng, path, radius=100.0)
    left, right = pic.pixel(int(W / 2 - r * 0.5), 90)[:3], pic.pixel(int(W / 2 + r * 0.5), 90)[:3]
    assert DARK[0] + 20 < left[0] < ORANGE[0] - 20 and DARK[0] + 20 < right[0] < ORANGE[0] - 20
    far_left, far_right = pic.pixel(int(W / 2 - r * 2), 90)[:3], pic.pixel(int(W / 2 + r * 2), 90)[:3]
    assert all(abs(a - b) <= 4 for a, b in zip(far_left, ORANGE))
    assert all(abs(a - b) <= 4 for a, b in zip(far_right, DARK))
    # the hue stays: a blend of orange and the dark red, never a new colour
    assert left[0] > left[1] > 0 and left[0] > left[2]
    # the frame's own corners stay solid (alpha averaged too: no see-through edge)
    assert all(abs(a - b) <= 4 for a, b in zip(pic.pixel(0, 0)[:3], ORANGE))


def test_radius_zero_changes_nothing(qapp, tmp_path, eng):
    path = picture(qapp, tmp_path, "half.png", lambda q: q.fillRect(0, 0, W // 2, H, QColor(*ORANGE)))
    a, b = one(eng, path), one(eng, path, radius=0.0)
    for x in (150, 159, 160, 170):
        assert a.pixel(x, 90)[:3] == b.pixel(x, 90)[:3]


def test_a_point_spreads_into_a_flat_disc(qapp, tmp_path):
    """A small white point on black: the lens's disc stays level out to most of the radius and stops past it, while
    the ordinary Blur (a Gaussian) peaks in the middle and fades at once."""
    from pr7ve import mlt
    eng = mlt.Engine(640, 360, (25, 1))
    try:
        img = QImage(640, 360, QImage.Format.Format_RGB32)
        img.fill(QColor(0, 0, 0))
        q = QPainter(img)
        q.fillRect(316, 176, 8, 8, QColor(255, 255, 255))
        q.end()
        path = str(tmp_path / "point.png")
        img.save(path)
        r = fx.LENS_REACH * 360

        def row(kind, **values):
            p = Project(640, 360)
            m = p.add_media(path, build.probe(eng, path))
            c = p.place(getattr(m, "id", m), "v1", None, 0, 0, 24)[0]
            fx.change(p, c.id, fx.add(p, c.id, kind), **values)
            pic = build.Timeline(eng, p).producer.picture(5)
            return lambda dx: pic.pixel(int(320 + dx), 180)[0]

        lens = row("lens_blur", radius=100.0)
        assert lens(0) >= 5
        assert lens(r * 0.6) >= 0.7 * lens(0)               # level out to well past half the radius
        assert lens(r * 1.5) <= 1                            # and nothing past the disc
        gauss = row("blur", strength=30.0)
        assert gauss(r * 0.6) < 0.5 * gauss(0)               # the Gaussian, for contrast, has fallen away
    finally:
        eng.close()


def test_points():
    e = fx.new("lens_blur")
    pts = fx.lens_points({**e, "radius": 100.0})
    assert len(pts) == 1 + sum(fx.LENS_RINGS)
    assert max((x * x + y * y) ** 0.5 for x, y in pts) == pytest.approx(fx.LENS_REACH)
    assert "SW" in fx.lens_expr(e) and "SH" in fx.lens_expr(e)
