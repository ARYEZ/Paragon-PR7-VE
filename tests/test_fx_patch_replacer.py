"""Resolve's Patch Replacer (0.220.0): a round patch of the picture copied from the Source place covers the Target
place; on pink with a white square in the middle, a target over the square and a source on plain pink hides the
square, a source on the square copies it elsewhere, and everything outside the patch is untouched. Softness feathers
the patch's edge."""
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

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
def shot(qapp, tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*PINK))
    q = QPainter(img)
    q.fillRect(150, 80, 20, 20, QColor(255, 255, 255))         # a white square round the middle (160, 90)
    q.end()
    path = str(tmp_path / "shot.png")
    img.save(path)
    return path


def frame(eng, path, **values):
    p = Project(W, H)
    m = p.add_media(path, build.probe(eng, path))
    c = p.place(getattr(m, "id", m), "v1", None, 0, 0, 24)[0]
    if values:
        fx.change(p, c.id, fx.add(p, c.id, "patch"), **values)
    pic = build.Timeline(eng, p).producer.picture(3)
    return lambda x, y: tuple(pic.pixel(x, y)[:3])


def near(a, b, tol=6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_hides_the_square(eng, shot):
    before = frame(eng, shot)
    assert near(before(160, 90), (255, 255, 255))
    after = frame(eng, shot, x=0.0, y=0.0, size=12.0, src_x=25.0, src_y=0.0, softness=0.0)
    assert near(after(160, 90), PINK)
    assert near(after(152, 82), PINK)                           # the whole square, corners too


def test_copies_from_the_source(eng, shot):
    # target 25 % of the width to the right of the middle (x 240), source the middle: the square appears there
    after = frame(eng, shot, x=25.0, y=0.0, size=12.0, src_x=0.0, src_y=0.0, softness=0.0)
    assert near(after(240, 90), (255, 255, 255))
    assert near(after(160, 90), (255, 255, 255))                # the source itself stays


def test_outside_untouched_and_soft_edge(eng, shot):
    hard = frame(eng, shot, x=0.0, y=0.0, size=12.0, src_x=25.0, src_y=0.0, softness=0.0)
    assert near(hard(60, 30), PINK) and near(hard(290, 160), PINK)
    soft = frame(eng, shot, x=0.0, y=0.0, size=12.0, src_x=0.0, src_y=30.0, softness=100.0)
    # a soft patch from plain pink: the middle still covered, its edge blends towards what was there
    assert near(soft(160, 90), PINK, tol=40)


def test_alpha_follows_only_the_samples():
    # the alpha expression swaps p( samples only: clip( and hypot( stay (the first version turned clip( into clialpha()
    assert fx.alpha_of("clip(p(X,Y),0,1)+hypot(1,2)") == "clip(alpha(X,Y),0,1)+hypot(1,2)"
