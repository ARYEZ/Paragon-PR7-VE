"""Color Palette (0.459.0, Resolve FX's): a strip of the picture's main colours along an edge, dark to light,
analysed every Update frames and held between; the rest of the picture untouched. Real renders of a picture
sequence that changes colours half way."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, colorpalette, fx, imgseq, mlt
from pr7ve.project import Project

W, H = 320, 180
DARK, MID, LIGHT = (40, 20, 30), (200, 40, 60), (240, 200, 150)
OTHER = (230, 120, 30)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture(scope="module")
def clip_dir(tmp_path_factory):
    """10 frames: three vertical bands; from frame 5 the middle band turns orange."""
    d = tmp_path_factory.mktemp("palette")
    for i in range(10):
        img = QImage(W, H, QImage.Format.Format_RGB32)
        q = QPainter(img)
        q.fillRect(0, 0, W // 3, H, QColor(*DARK))
        q.fillRect(W // 3, 0, W // 3 + 1, H, QColor(*(MID if i < 5 else OTHER)))
        q.fillRect(2 * W // 3, 0, W - 2 * W // 3, H, QColor(*LIGHT))
        q.end()
        assert img.save(str(d / f"f{i:03d}.png"))
    return d


def render(eng, d, frame, **params):
    p = Project(W, H)
    path, seq = imgseq.group([d / "f000.png"])[0]
    m = p.add_media(str(path), imgseq.probe(eng, path, seq))
    c = p.place(m.id, "v1", None, 0, 0, 9)[0]
    c.props["fx"] = [{**fx.new("color_palette"), **params}]
    tl = build.Timeline(eng, p)
    assert not tl.problems
    pic = tl.producer.picture(frame, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def near(a, b, tol=6):
    return np.abs(np.asarray(a, float) - np.asarray(b, float)).max() <= tol


def test_dominant_colours_dark_to_light():
    rgb = np.zeros((30, 60, 3), np.uint8)
    rgb[:, :20], rgb[:, 20:40], rgb[:, 40:] = LIGHT, DARK, MID
    got = colorpalette.dominant(rgb, 3)
    assert [tuple(c) for c in got] == [DARK, MID, LIGHT]
    assert colorpalette.dominant(rgb, 3) == got                       # the same every time
    assert len(colorpalette.dominant(rgb, 8)) == 3                    # no more than the picture holds


def test_strip_along_each_edge():
    for pos in colorpalette.POSITIONS:
        s = colorpalette.strip([DARK, LIGHT], 100, 50, pos, 20)
        assert s[..., 3].any() and s[..., 3].mean() < 0.3 * 255
    s = colorpalette.strip([DARK, LIGHT], 100, 50, "bottom", 20)
    assert s[45, 10, 3] == 255 and tuple(s[45, 10, :3]) == DARK and tuple(s[45, 90, :3]) == LIGHT
    assert s[20, 50, 3] == 0


def test_render_shows_the_swatches(eng, clip_dir):
    pic = render(eng, clip_dir, 0, colors=3, size=10, every=1)
    y = H - 6                                                       # inside the 18 px strip at the foot
    xs = [W // 6, W // 2, 5 * W // 6]
    assert [near(pic[y, x], c) for x, c in zip(xs, (DARK, MID, LIGHT))] == [True] * 3
    assert near(pic[H // 2, W // 2], MID)                           # the picture above untouched
    later = render(eng, clip_dir, 7, colors=3, size=10, every=1)
    shown = sorted([tuple(later[y, x]) for x in xs], key=lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])
    assert near(shown[1], OTHER)                                    # follows the new colours
    held = render(eng, clip_dir, 7, colors=3, size=10, every=50)    # analysed only at frame 0: held
    assert near(held[y, W // 2], MID)
    top = render(eng, clip_dir, 0, colors=3, size=10, position=1)
    assert near(top[5, W // 6], DARK) and near(top[H - 6, W // 6], DARK)   # the foot is the picture's own band
