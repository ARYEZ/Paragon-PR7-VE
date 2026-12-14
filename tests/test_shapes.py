"""Shapes (0.247.0, Fusion's Rectangle / Ellipse as generators): a filled rectangle or ellipse with an outline and
rounded corners, placed by Position, drawn by titles.shape; checked in the drawn picture and the built timeline."""
from PySide6.QtGui import QColor

from pr7ve import build, titleanim, titles
from pr7ve.project import TITLE, TITLE_KINDS, Project

W, H = 320, 180


def colour(img, x, y) -> tuple[int, int, int, int]:
    c = QColor(img.pixelColor(x, y))
    return c.red(), c.green(), c.blue(), c.alpha()


def shape(**kw):
    return {**TITLE, "text": "", "shape": "rect", "color": "#DE0639", "shape_w": 160.0, "shape_h": 90.0, "corner": 0.0, **kw}


def test_rectangle_fills_its_box_only(qapp):
    img = titles.render(shape(), W, H, W, H)
    assert colour(img, 160, 90) == (0xDE, 0x06, 0x39, 255)
    assert colour(img, 82, 47)[3] == 255 and colour(img, 237, 133)[3] == 255   # just inside the corners
    assert colour(img, 78, 90)[3] == 0 and colour(img, 160, 43)[3] == 0        # just outside
    moved = titles.render(shape(tx=80.0, ty=45.0), W, H, W, H)                  # Position: right and up
    assert colour(moved, 240, 45)[3] == 255 and colour(moved, 100, 120)[3] == 0


def test_project_size_scales_it(qapp):
    img = titles.render(shape(shape_w=960.0, shape_h=540.0), W, H, 1920, 1080)  # half the frame either way
    assert colour(img, 82, 47)[3] == 255 and colour(img, 78, 47)[3] == 0


def test_ellipse_and_corners(qapp):
    e = titles.render(shape(shape="ellipse"), W, H, W, H)
    assert colour(e, 160, 90)[3] == 255 and colour(e, 160, 50)[3] == 255
    assert colour(e, 84, 49)[3] == 0                                           # the box's corner stays clear
    sharp = titles.render(shape(), W, H, W, H)
    round_ = titles.render(shape(corner=30.0), W, H, W, H)
    assert colour(sharp, 81, 46)[3] == 255 and colour(round_, 81, 46)[3] == 0


def test_outline(qapp):
    img = titles.render(shape(stroke=8.0, stroke_color="#F4B49A"), W, H, W, H)
    assert colour(img, 80, 90)[:3] == (0xF4, 0xB4, 0x9A)                        # on the edge
    assert colour(img, 160, 90)[:3] == (0xDE, 0x06, 0x39)                       # inside still filled


def test_generators_on_the_timeline_with_animation(eng, qapp):
    assert TITLE_KINDS["rectangle"]["shape"] == "rect" and TITLE_KINDS["ellipse"]["shape"] == "ellipse"
    p = Project(W, H)
    c = p.add_title("rectangle", "v1", 0, 30)
    c.props.update(shape_w=160.0, shape_h=90.0, anim_in="grow", anim_in_frames=10)
    tl = build.Timeline(eng, p)
    rest = tl.producer.picture(20)
    assert rest.pixel(160, 90)[0] > 180 and rest.pixel(60, 90)[0] < 20
    start = tl.producer.picture(0)
    assert start.pixel(160, 90)[0] < 20                                         # grow starts see-through
    assert titleanim.keys({**TITLE, **c.props}, 30, 0, W, H) is not None


def test_panel_shows_size_only_for_shapes(qapp):
    from pr7ve.title_panel import TitlePanel
    panel = TitlePanel()
    panel.set_clip(shape(), 100, 1920, 1080)
    assert not panel.knobs["shape_w"].isHidden() and panel.knobs["shape_h"].value == 90
    panel.set_clip({**TITLE}, 100, 1920, 1080)
    assert panel.knobs["shape_w"].isHidden() and panel.shape_label.isHidden()
