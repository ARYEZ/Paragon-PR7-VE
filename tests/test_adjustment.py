"""Adjustment clips (Resolve's): read back from real built pictures. Its effects, grade and transform change what the
tracks below it make, only for its frames; the tracks above go over the changed picture untouched; it has no picture
of its own; switched off or on a hidden track it does nothing."""
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx
from pr7ve.project import Project

from test_composite import H, W, near, picture, px


def left_half(path, colour):
    """`colour` on the left half, see-through on the right."""
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.fillRect(0, 0, W // 2, H, QColor(colour))
    p.end()
    assert img.save(str(path))
    return path


@pytest.fixture
def pics(tmp_path, qapp):
    return {"orange": picture(tmp_path / "orange.png", "#FF8040"),
            "blue": left_half(tmp_path / "blue.png", "#2040C0")}


def layered(eng, pics, above=True):
    """orange on V1 (0-49), an adjustment clip on V2 (10-29), blue over the left half on V3 (0-49)."""
    p = Project(W, H)
    o = p.add_media(str(pics["orange"]), build.probe(eng, str(pics["orange"]))).id
    p.place(o, "v1", None, 0, 0, 49)
    v2 = p.add_track("video")
    adj = p.add_title("adjustment", v2.id, 10, 20)
    if above:
        b = p.add_media(str(pics["blue"]), build.probe(eng, str(pics["blue"]))).id
        v3 = p.add_track("video")
        p.place(b, v3.id, None, 0, 0, 49)
    return p, adj


def test_it_has_no_picture_of_its_own(eng, pics):
    p, adj = layered(eng, pics)
    assert p.is_adjustment(adj) and p.is_title(adj)
    assert near(px(eng, p, 15, 240), (255, 128, 64))


def test_effects_change_the_tracks_below_for_its_frames_only(eng, pics):
    p, adj = layered(eng, pics)
    fx.add(p, adj.id, "invert")
    assert near(px(eng, p, 5, 240), (255, 128, 64))          # before it
    assert near(px(eng, p, 15, 240), (0, 127, 191))          # V1 under it: a negative
    assert near(px(eng, p, 35, 240), (255, 128, 64))         # after it
    assert near(px(eng, p, 15, 60), (0x20, 0x40, 0xC0))      # V3 above it: untouched


def test_its_grade(eng, pics):
    p, adj = layered(eng, pics, above=False)
    adj.props["gain"] = (0.5, 0.5, 0.5)
    r, g, b = px(eng, p, 15, 240)
    assert r < 160 and g < 90 and b < 50
    assert near(px(eng, p, 5, 240), (255, 128, 64))


def test_its_transform_moves_the_whole_picture_below(eng, pics):
    p, adj = layered(eng, pics, above=False)
    adj.props["x"] = W / 2                                  # half the frame to the right: black comes in on the left
    assert near(px(eng, p, 15, 40), (0, 0, 0))
    assert near(px(eng, p, 15, 240), (255, 128, 64))
    assert near(px(eng, p, 5, 40), (255, 128, 64))


@pytest.mark.parametrize("how", ["disabled", "hidden"])
def test_off_does_nothing(eng, pics, how):
    p, adj = layered(eng, pics)
    fx.add(p, adj.id, "invert")
    if how == "disabled":
        adj.props["disabled"] = True
    else:
        p.video_tracks()[1].hidden = True
    assert near(px(eng, p, 15, 240), (255, 128, 64))


def test_it_survives_a_blade_and_a_save(eng, pics):
    p, adj = layered(eng, pics)
    fx.add(p, adj.id, "invert")
    p.blade(20)
    q = Project.from_dict(p.to_dict())
    assert sum(q.is_adjustment(c) for t in q.tracks for c in t.clips) == 2
    for n in (12, 25):
        assert near(px(eng, q, n, 240), (0, 127, 191))
