"""Magic Mask (0.444.0), by colour, without a trained model: the patch of the point's colour joined to the point is
kept and the rest is see-through; another thing of the same colour that doesn't touch it isn't kept; with Track the
matte follows the thing as it moves; Invert keeps the rest. Real renders of a moving red square over V1's grey."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx, imgseq, magicmask, mlt
from pr7ve.project import Project

W, H = 320, 180
BACK, RED, BELOW = (90, 90, 90), (220, 30, 50), (20, 20, 20)


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture(scope="module")
def clip_dir(tmp_path_factory):
    """A 12-frame picture sequence: a red square moving right 8 px a frame, and a red dot far away."""
    d = tmp_path_factory.mktemp("magic")
    for i in range(12):
        img = QImage(W, H, QImage.Format.Format_RGB32)
        q = QPainter(img)
        q.fillRect(0, 0, W, H, QColor(*BACK))
        q.fillRect(60 + 8 * i, 60, 60, 60, QColor(*RED))
        q.fillRect(280, 20, 20, 20, QColor(*RED))
        q.end()
        assert img.save(str(d / f"f{i:03d}.png"))
    return d


def render(eng, d, frame, **params):
    p = Project(W, H)
    path, seq = imgseq.group([d / "f000.png"])[0]
    m = p.add_media(str(path), imgseq.probe(eng, path, seq))
    c = p.place(m.id, "v1", None, 0, 0, 11)[0]
    c.props["fx"] = [{**fx.new("magic_mask"), **params}]
    pic = build.Timeline(eng, p).producer.picture(frame, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def test_grow_keeps_only_the_joined_patch():
    rgb = np.zeros((40, 60, 3), np.uint8) + 90
    rgb[5:15, 5:15] = RED
    rgb[25:35, 40:50] = RED
    m = magicmask.grow(rgb, (10, 10), 0.2)
    assert m[10, 10] and m[5, 5] and m[14, 14] and not m[30, 45] and not m[20, 20]
    assert not magicmask.grow(rgb, (-5, 10), 0.2).any()


def test_follow_moves_the_point():
    pics = []
    for i in range(4):
        rgb = np.zeros((60, 100, 3), np.uint8) + 90
        rgb[20:40, 20 + 4 * i:40 + 4 * i] = RED
        pics.append(rgb)
    pts = magicmask.follow(pics, (30.0, 30.0))
    assert pts[-1][0] > 38 and abs(pts[-1][1] - 30) < 3


def alpha(out, x, y):
    """How much of the picture shows there, 0..255 (the timeline lays it over black)."""
    v = out[y, x]
    if v[0] > 150:
        return 255.0 * min(1.0, v[0] / RED[0])            # red: the square or the dot
    return 255.0 * min(1.0, v[1] / BACK[1])               # grey


def test_the_thing_is_kept_and_followed(eng, clip_dir):
    # point on the square at frame 0 (x 90 px = -43.75 % of the half width, y 90 px = middle)
    x = (90 - W / 2) / (W / 2) * 100
    first = render(eng, clip_dir, 0, x=x, y=0.0, softness=0.0)
    assert alpha(first, 90, 90) > 240            # the square
    assert alpha(first, 20, 90) < 15             # the grey round it
    assert alpha(first, 290, 30) < 15            # the other red thing, not joined
    late = render(eng, clip_dir, 10, x=x, y=0.0, softness=0.0)
    assert alpha(late, 160, 90) > 240            # the square has moved right 80 px: still kept
    assert alpha(late, 70, 90) < 15              # where it was
    still = render(eng, clip_dir, 10, x=x, y=0.0, softness=0.0, track=0.0)
    # untracked: the point stays at (90, 90), which the square has left by frame 10: the grey is kept instead
    assert alpha(still, 160, 90) < 15 and alpha(still, 20, 90) > 240
    inv = render(eng, clip_dir, 0, x=x, y=0.0, softness=0.0, invert=1.0)
    assert alpha(inv, 90, 90) < 15 and alpha(inv, 20, 90) > 240
