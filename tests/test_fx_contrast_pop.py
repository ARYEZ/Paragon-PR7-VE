"""Resolve's Contrast Pop (0.191.0): edges and textures get more contrast while flat areas stay as they were; a
larger Amount pops more, and Amount 0 changes nothing."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture
def card(tmp_path):
    """Mid grey with a lighter grey square: a soft edge's contrast to measure, and flat areas."""
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(110, 110, 110))
    q = QPainter(img)
    q.fillRect(120, 50, 80, 80, QColor(150, 150, 150))
    q.end()
    path = tmp_path / "card.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 24)[0]
    if params:
        c.props["fx"] = [{**fx.new("contrast_pop"), **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def edge(img):
    """The step across the square's left edge (at x 120): the pixel inside minus the pixel outside."""
    return img[90, 120].mean() - img[90, 119].mean()


def test_edges_pop_and_flat_areas_stay(eng, card):
    plain = render(eng, card)
    popped = render(eng, card, amount=80.0, size=50.0)
    assert edge(popped) > edge(plain) + 10
    assert abs(popped[90, 30].mean() - plain[90, 30].mean()) <= 2     # flat grey, far from the edge
    assert abs(popped[90, 160].mean() - plain[90, 160].mean()) <= 2    # the square's flat middle
    s = popped[90, 120]
    assert max(s) - min(s) <= 3                                        # grey stays grey


def test_amount(eng, card):
    plain = render(eng, card)
    little = render(eng, card, amount=20.0)
    more = render(eng, card, amount=90.0)
    assert edge(more) > edge(little) > edge(plain)
    assert np.abs(render(eng, card, amount=0.0) - plain).max() <= 1


def test_size_is_scaled_and_odd():
    assert fx.pop_size(0, 1.0) == 5 and fx.pop_size(100, 1.0) == 13
    assert fx.pop_size(20, 0.25) == 3 and fx.pop_size(100, 0.5) == 13


def test_full_hd_unsharp_masks_work(card):
    """FFmpeg's unsharp refuses a matrix over 13 x 13 and MLT then plays the clip without it: Midtone Detail (23 at
    1080 lines until 0.191.0) and Contrast Pop must still change a 1080p picture."""
    from pr7ve import mlt
    big = mlt.Engine(1920, 1080, (25, 1))
    try:
        def shot(**props):
            p = Project(1920, 1080)
            m = p.add_media(str(card), build.probe(big, str(card)))
            c = p.place(m.id, "v1", None, 0, 0, 24)[0]
            c.props.update(props)
            pic = build.Timeline(big, p).producer.picture(5, 640, 360)
            return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)
        plain = shot()
        assert np.abs(shot(midtone_detail=1.0) - plain).max() >= 8
        assert np.abs(shot(fx=[{**fx.new("contrast_pop"), "amount": 100.0}]) - plain).max() >= 8
    finally:
        big.close()
