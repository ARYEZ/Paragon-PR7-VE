"""Composite modes and Cropping on real pictures, read back from the built timeline: each mode is cairoblend's maths on
the pixels (multiply, screen, add, difference, darken, lighten), only over that clip's frames (the clip before it on the
same track composites normally), see-through parts of a blended clip keep the picture below, and a crop makes that strip
of the clip see-through, scaled with a render at another size."""
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, edits, mlt
from pr7ve.project import COMPOSITE_MODES, Project

W, H = 320, 180


def picture(path, colour, left_half=False):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    p.fillRect(0, 0, W // 2 if left_half else W, H, QColor(colour))
    p.end()
    assert img.save(str(path))
    return path


@pytest.fixture
def pics(tmp_path, qapp):
    return {"grey": picture(tmp_path / "grey.png", "#808080"), "orange": picture(tmp_path / "orange.png", "#FF8040"),
            "blue": picture(tmp_path / "blue.png", "#2040C0")}


def stack(eng, pics, mode, top="orange"):
    """grey on V1 (frames 0-49); on V2 `top` from 0-24 normal, then from 25-49 in `mode`."""
    p = Project(W, H)
    g = p.add_media(str(pics["grey"]), build.probe(eng, str(pics["grey"]))).id
    o = p.add_media(str(pics[top]), build.probe(eng, str(pics[top]))).id
    p.place(g, "v1", None, 0, 0, 49)
    v2 = p.add_track("video")
    p.place(o, v2.id, None, 0, 0, 24)
    c = p.place(o, v2.id, None, 25, 0, 24)[0]
    c.props["composite"] = mode
    return p, c


def px(eng, p, n, x=160, y=90):
    return build.Timeline(eng, p).producer.picture(n).pixel(x, y)[:3]


def near(a, b, tol=6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


@pytest.mark.parametrize("mode, want", [
    ("multiply", (128, 64, 32)),        # 0x80 x (FF, 80, 40) / 255
    ("screen", (255, 192, 160)),        # 1 - (1 - a)(1 - b)
    ("add", (255, 255, 192)),           # a + b, clipped
    ("difference", (127, 0, 64)),       # |a - b|
    ("darken", (128, 128, 64)),
    ("lighten", (255, 128, 128)),
])
def test_modes_mix_with_the_picture_below(eng, pics, mode, want):
    p, _c = stack(eng, pics, mode)
    assert near(px(eng, p, 10), (255, 128, 64))          # the clip before it: Normal, it covers the grey
    assert near(px(eng, p, 35), want), px(eng, p, 35)


def test_every_listed_mode_builds(eng, pics):
    for mode in COMPOSITE_MODES:
        p, _c = stack(eng, pics, mode)
        tl = build.Timeline(eng, p)
        assert tl.problems == [] and tl.producer.picture(35).width == W


def test_see_through_parts_keep_the_picture_below(eng, pics):
    p, c = stack(eng, pics, "multiply")
    c.props["zoom"] = 0.5                                   # a small picture in the middle
    assert near(px(eng, p, 35, 5, 5), (128, 128, 128))      # outside it: the grey, untouched
    assert near(px(eng, p, 35), (128, 64, 32))


def test_switched_off_and_unknown_modes_composite_normally(eng, pics):
    p, c = stack(eng, pics, "multiply")
    c.props["disabled"] = True
    assert near(px(eng, p, 35), (128, 128, 128))            # off: a gap, the grey shows
    c.props["disabled"] = False
    c.props["composite"] = "nonsense"
    assert near(px(eng, p, 35), (255, 128, 64))


def test_crop_shows_the_track_below(eng, pics):
    p, c = stack(eng, pics, "normal")
    c.props.update(crop_l=80, crop_t=40)
    assert near(px(eng, p, 35, 40, 90), (128, 128, 128))    # in the left strip: the grey
    assert near(px(eng, p, 35, 160, 20), (128, 128, 128))   # in the top strip
    assert near(px(eng, p, 35, 200, 120), (255, 128, 64))   # the rest of the clip
    c.props.update(crop_l=0, crop_t=0, crop_r=80, crop_b=40)
    assert near(px(eng, p, 35, 300, 90), (128, 128, 128)) and near(px(eng, p, 35, 100, 170), (128, 128, 128))
    assert near(px(eng, p, 35, 100, 90), (255, 128, 64))


def test_crop_scales_with_the_render_size(pics):
    p = Project(W, H)
    small = mlt.Engine(W // 2, H // 2, (25, 1))
    try:
        p2, c = stack(small, pics, "normal")
        whole = build.Timeline(small, p2).producer.picture(35).pixel(90, 45)[:3]
        c.props.update(crop_l=160)                          # half the project's width
        pic = build.Timeline(small, p2).producer.picture(35)
        # Windows' MLT 7.42 scales the orange to (242, 119, 68) at this size: compare with the uncropped render, so
        # the test checks where the crop's edge lands, not the engine's colour conversion
        assert near(pic.pixel(70, 45)[:3], (128, 128, 128)) and near(pic.pixel(90, 45)[:3], whole)
        assert not near(whole, (128, 128, 128), 40)
    finally:
        small.close()


def test_crop_then_transform_moves_together(eng, pics):
    p, c = stack(eng, pics, "normal")
    c.props.update(crop_r=160, x=80.0)                     # right half cropped, then moved right by a quarter
    assert near(px(eng, p, 35, 60, 90), (128, 128, 128))    # the picture's left edge moved right: grey there
    assert near(px(eng, p, 35, 200, 90), (255, 128, 64))
    assert near(px(eng, p, 35, 280, 90), (128, 128, 128))  # its cropped half: see-through


def test_paste_attributes_carries_the_mode(eng, pics):
    p, c = stack(eng, pics, "screen")
    other = p.video_tracks()[1].clips[0]
    copied = edits.copy_clips(p, [c.id])
    edits.paste_attributes(p, copied, [other.id], ["composite"])
    assert other.get("composite") == "screen"
