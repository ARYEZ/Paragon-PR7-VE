"""Resolve's Alpha Matte Shrink and Grow (0.214.0): after a Luma Keyer takes the black out round a white square, a
negative Amount pulls the matte's edge in (the pink below shows further in) and a positive one pushes it out (the
keyed-out black comes back as a border); 0 changes nothing, and the effect before the keyer has nothing to act on."""
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx
from pr7ve.project import Project

W, H = 320, 180
PINK, WHITE, BLACK = (224, 80, 122), (255, 255, 255), (0, 0, 0)


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def pics(qapp, tmp_path):
    out = {}
    for name in ("pink", "square"):
        img = QImage(W, H, QImage.Format.Format_RGB32)
        img.fill(QColor("#E0507A" if name == "pink" else "#000000"))
        if name == "square":
            q = QPainter(img)
            q.fillRect(110, 40, 100, 100, QColor(*WHITE))        # its left edge at x = 110
            q.end()
        out[name] = str(tmp_path / f"{name}.png")
        img.save(out[name])
    return out


def row(eng, pics, amount=None, before=False):
    p = Project(W, H)
    ids = {}
    for name in ("pink", "square"):
        m = p.add_media(pics[name], build.probe(eng, pics[name]))
        ids[name] = getattr(m, "id", m)
    p.place(ids["pink"], "v1", None, 0, 0, 24)
    if len(p.video_tracks()) < 2:
        p.add_track("video")
    c = p.place(ids["square"], p.video_tracks()[1].id, None, 0, 0, 24)[0]
    if amount is not None and before:
        fx.change(p, c.id, fx.add(p, c.id, "matte"), amount=amount)
    fx.change(p, c.id, fx.add(p, c.id, "luma_key"), level=0.0, range=10.0, softness=0.0)
    if amount is not None and not before:
        fx.change(p, c.id, fx.add(p, c.id, "matte"), amount=amount)
    pic = build.Timeline(eng, p).producer.picture(5)
    return lambda x: tuple(pic.pixel(x, 90)[:3])


def near(a, b, tol=4):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_keyed_square(eng, pics):
    at = row(eng, pics)
    assert near(at(106), PINK) and near(at(114), WHITE)


def test_shrink_pulls_the_edge_in(eng, pics):
    reach = fx.MATTE_REACH * H                       # Amount 100: this many pixels
    at = row(eng, pics, -100.0)
    assert near(at(int(110 + reach * 0.6)), PINK)    # the square's rim is gone
    assert near(at(int(110 + reach * 1.5)), WHITE)   # its middle stays


def test_grow_pushes_the_edge_out(eng, pics):
    reach = fx.MATTE_REACH * H
    at = row(eng, pics, 100.0)
    assert near(at(int(110 - reach * 0.6)), BLACK)   # the keyed-out black comes back round it
    assert near(at(int(110 - reach * 1.5)), PINK)
    assert near(at(150), WHITE)


def test_zero_and_before_the_keyer(eng, pics):
    plain = row(eng, pics)
    for at in (row(eng, pics, 0.0), row(eng, pics, -100.0, before=True)):
        assert all(at(x) == plain(x) for x in (104, 108, 112, 116, 150))
