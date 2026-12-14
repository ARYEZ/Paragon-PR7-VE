"""Resolve's Drop Shadow (0.212.0): a white picture zoomed to half size over a pink one. The shadow darkens the pink
just past the picture's corner in the shadow's direction, never the picture itself or the other side; Angle moves it,
Strength 0 leaves the frame as it was, and a picture filling the frame casts nothing that shows."""
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, fx
from pr7ve.project import Project

W, H = 320, 180
PINK = (224, 80, 122)


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def pics(qapp, tmp_path):
    out = {}
    for name, col in (("pink", "#E0507A"), ("white", "#FFFFFF")):
        img = QImage(W, H, QImage.Format.Format_RGB32)
        img.fill(QColor(col))
        out[name] = str(tmp_path / f"{name}.png")
        img.save(out[name])
    return out


def layered(eng, pics, zoom=0.5, **values):
    """Pink on V1, white on V2 (zoomed: its box is x 80..240, y 45..135) with a Drop Shadow."""
    p = Project(W, H)
    ids = {}
    for name in ("pink", "white"):
        m = p.add_media(pics[name], build.probe(eng, pics[name]))
        ids[name] = getattr(m, "id", m)
    p.place(ids["pink"], "v1", None, 0, 0, 24)
    if len(p.video_tracks()) < 2:
        p.add_track("video")
    c = p.place(ids["white"], p.video_tracks()[1].id, None, 0, 0, 24)[0]
    if zoom != 1:
        p.set_props([c.id], zoom=zoom)
    if values is not None:
        i = fx.add(p, c.id, "drop_shadow")
        if values:
            fx.change(p, c.id, i, **values)
    return p


def pixels(eng, p, *points):
    pic = build.Timeline(eng, p).producer.picture(5)
    return [tuple(pic.pixel(x, y)[:3]) for x, y in points]


def darker(rgb, by=40):
    return sum(PINK) - sum(rgb) > by


def near(a, b, tol=4):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_the_shadow_falls_down_right_by_default(eng, pics):
    below_right, inside, above_left, beside = pixels(
        eng, layered(eng, pics), (243, 139), (160, 90), (76, 40), (243, 60))
    assert darker(below_right)                 # Angle -45: down and to the right of the corner
    assert near(inside, (255, 255, 255))       # never over the picture itself
    assert near(above_left, PINK)              # nothing on the other side
    assert darker(beside)                      # the right edge's shadow, all the way down that side


def test_angle_moves_it(eng, pics):
    below_right, above_left = pixels(eng, layered(eng, pics, angle=135.0), (243, 139), (76, 40))
    assert near(below_right, PINK) and darker(above_left)


def test_strength_and_softness(eng, pics):
    p = layered(eng, pics, strength=0.0)
    assert near(pixels(eng, p, (243, 139))[0], PINK)
    strong, weak = (pixels(eng, layered(eng, pics, strength=s, softness=0.0), (243, 139))[0] for s in (100.0, 30.0))
    assert sum(strong) < sum(weak) < sum(PINK)
    # hard edge: just inside the shadow's corner is dark, just outside it isn't; soft: in between at the edge
    hard_in, hard_out = pixels(eng, layered(eng, pics, softness=0.0), (244, 140), (249, 145))
    assert darker(hard_in, 100) and near(hard_out, PINK)
    soft_out = pixels(eng, layered(eng, pics, softness=100.0), (249, 145))[0]
    assert darker(soft_out, 10)


def test_full_frame_picture_casts_nothing_that_shows(eng, pics):
    plain = pixels(eng, layered(eng, pics, zoom=1), (10, 10), (310, 170), (160, 90))
    assert all(near(c, (255, 255, 255)) for c in plain)


def test_offsets():
    e = fx.new("drop_shadow")
    dx, dy = fx.shadow_offset({**e, "angle": 0.0, "distance": 100.0})
    assert dx == pytest.approx(fx.SHADOW_REACH) and dy == pytest.approx(0)
    dx, dy = fx.shadow_offset({**e, "angle": 90.0, "distance": 50.0})
    assert dx == pytest.approx(0, abs=1e-9) and dy == pytest.approx(-fx.SHADOW_REACH / 2)   # up
    assert len(fx.shadow_points({**e, "softness": 0.0})) == 1
    assert len(fx.shadow_points(e)) == 1 + sum(fx.SHADOW_RINGS)
